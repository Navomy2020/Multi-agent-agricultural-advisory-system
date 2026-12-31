"""POST and GET /health/plan/{case_id}, and the case history, with real PostgreSQL (seeded).

Cases are put straight into the state each test needs, so no photo or model is involved.
"""

import os
import subprocess
import sys
import uuid
from datetime import date, timedelta
from types import SimpleNamespace

import pytest
from conftest import new_field
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator
from sqlalchemy import func, select
from test_contract import OPENAPI_URI, OPERATIONS, REGISTRY, pointer

from app.api.diagnose import session_scope
from app.cases.history import get_case_history
from app.cases.state_machine import CaseNotFound, Event, create_case, transition
from app.config import REPO_ROOT, get_settings
from app.db.models import Case, CaseState, Field, Plan, PlanPreference
from app.main import app
from app.plans import provider as providers

REQUEST = {"preference": "organic", "days_to_harvest": None}
TO_CONFIRMED = (Event.GATE_PASSED, Event.CNN_PREDICTED, Event.ENGINE_CONFIRM)


@pytest.fixture
def client(scope):
    app.dependency_overrides[session_scope] = lambda: scope
    yield TestClient(app)
    app.dependency_overrides.clear()


def make_case(scope, events=TO_CONFIRMED, diagnosis: str | None = "blast") -> str:
    field_id = new_field(scope)
    with scope() as s:
        case = create_case(s, field_id)
        for e in events:
            transition(s, case.id, e)
        case.diagnosis = diagnosis
        return str(case.id)


def check(operation_id: str, response, status: int) -> None:
    """Status as expected, and the body matches openapi.yaml's schema for it."""
    assert response.status_code == status, response.text
    method, path, op = OPERATIONS[operation_id]
    node = op["responses"][str(status)]
    ref = node.get("$ref") or "#" + pointer("paths", path, method.lower(), "responses", str(status))
    validator = Draft202012Validator(
        {"$ref": OPENAPI_URI + ref + pointer("content", "application/json", "schema")},
        registry=REGISTRY, format_checker=Draft202012Validator.FORMAT_CHECKER,
    )
    errors = [e.message for e in validator.iter_errors(response.json())]
    assert not errors, errors


def state_and_plans(scope, case_id: str) -> tuple[CaseState, int]:
    with scope() as s:
        count = s.scalar(select(func.count()).select_from(Plan).where(Plan.case_id == uuid.UUID(case_id)))
        return s.get(Case, uuid.UUID(case_id)).state, count


def test_post_issues_the_stub_plan_and_get_returns_it(client, scope) -> None:
    case_id = make_case(scope)

    issued = client.post(f"/health/plan/{case_id}", json=REQUEST)

    check("createPlan", issued, 200)
    assert issued.headers["X-Plan-Source"] == "stub"
    assert issued.json()["plan"]["case_id"] == case_id
    assert state_and_plans(scope, case_id) == (CaseState.PLAN_ISSUED, 1)
    with scope() as s:
        case = s.get(Case, uuid.UUID(case_id))
        assert case.preference == PlanPreference.organic and case.days_to_harvest is None

    got = client.get(f"/health/plan/{case_id}")
    check("getPlan", got, 200)
    assert got.json() == issued.json() and got.headers["X-Plan-Source"] == "stub"


def test_a_second_post_returns_the_saved_plan(client, scope) -> None:
    case_id = make_case(scope)
    first = client.post(f"/health/plan/{case_id}", json=REQUEST)

    again = client.post(f"/health/plan/{case_id}", json={"preference": "chemical", "days_to_harvest": 5})

    check("createPlan", again, 200)
    assert again.json() == first.json()
    assert state_and_plans(scope, case_id) == (CaseState.PLAN_ISSUED, 1)
    with scope() as s:  # the second answers are ignored
        assert s.get(Case, uuid.UUID(case_id)).preference == PlanPreference.organic
    history = get_case_history(uuid.UUID(case_id), scope)
    assert [e.payload.get("to") for e in history].count("PLAN_ISSUED") == 1


def test_get_before_the_plan_is_issued_is_409(client, scope) -> None:
    case_id = make_case(scope)
    check("getPlan", client.get(f"/health/plan/{case_id}"), 409)
    assert state_and_plans(scope, case_id) == (CaseState.CONFIRMED, 0)  # GET changes nothing


@pytest.mark.parametrize(
    "events",
    [(), (Event.GATE_REFUSED,), (Event.GATE_PASSED, Event.CNN_PREDICTED, Event.ENGINE_ASK),
     (Event.GATE_PASSED, Event.CNN_PREDICTED, Event.ENGINE_ESCALATE), (*TO_CONFIRMED, Event.SUPERSEDED)],
    ids=["NEW", "RETAKE", "ASKING", "ESCALATED", "SUPERSEDED"],
)
def test_a_case_that_is_not_confirmed_is_409(client, scope, events) -> None:
    case_id = make_case(scope, events, diagnosis=None)
    check("createPlan", client.post(f"/health/plan/{case_id}", json=REQUEST), 409)
    check("getPlan", client.get(f"/health/plan/{case_id}"), 409)
    assert state_and_plans(scope, case_id)[1] == 0


def test_a_healthy_case_has_no_plan(client, scope) -> None:
    case_id = make_case(scope, diagnosis="normal")
    check("createPlan", client.post(f"/health/plan/{case_id}", json=REQUEST), 409)
    check("getPlan", client.get(f"/health/plan/{case_id}"), 409)
    assert state_and_plans(scope, case_id) == (CaseState.CONFIRMED, 0)


def test_unknown_case_is_404(client, scope) -> None:
    check("createPlan", client.post(f"/health/plan/{uuid.uuid4()}", json=REQUEST), 404)
    check("getPlan", client.get(f"/health/plan/{uuid.uuid4()}"), 404)


@pytest.mark.parametrize(
    "body",
    [{}, {"preference": "organic"}, {"preference": "magic", "days_to_harvest": 1},
     {"preference": "any", "days_to_harvest": -1}, {"preference": "any", "days_to_harvest": 1, "extra": 1}],
)
def test_a_bad_request_body_is_422(client, scope, body) -> None:
    case_id = make_case(scope)
    check("createPlan", client.post(f"/health/plan/{case_id}", json=body), 422)
    assert state_and_plans(scope, case_id) == (CaseState.CONFIRMED, 0)


# ---- PLAN_PROVIDER=generator: member B's generator, on the seeded knowledge tables ----


@pytest.fixture
def generator(monkeypatch):
    monkeypatch.setenv("PLAN_PROVIDER", "generator")
    monkeypatch.setenv("PLAN_STUB_FALLBACK", "false")
    get_settings.cache_clear()
    yield monkeypatch
    monkeypatch.undo()
    get_settings.cache_clear()


def post_plan(client, case_id: str, preference: str = "any"):
    return client.post(f"/health/plan/{case_id}", json={"preference": preference, "days_to_harvest": None})


@pytest.mark.parametrize(("area_ha", "millilitres"), [(0.4, 300), (2, 1500)])
def test_blast_quantities_are_scaled_to_the_field(client, scope, generator, area_ha, millilitres) -> None:
    case_id = make_case(scope)
    with scope() as s:
        s.get(Field, s.get(Case, uuid.UUID(case_id)).field_id).area_ha = area_ha

    issued = post_plan(client, case_id)

    check("createPlan", issued, 200)
    assert issued.headers["X-Plan-Source"] == "generator"
    plan = issued.json()["plan"]
    assert plan["case_id"] == case_id and plan["disease_id"] == "blast"
    assert plan["field"] == {"area_ha": area_ha, "stage_das": 40, "days_to_harvest": plan["harvest"]["days_to_harvest"]}
    spray = next(s for s in plan["steps"] if s["action"] == "spray")
    assert (spray["treatment_id"], spray["quantity"], spray["unit"]) == ("tr_blast_01", millilitres, "unit.ml")
    assert plan["next_check_date"] == (date.today() + timedelta(days=7)).isoformat()
    with scope() as s:
        row = s.scalars(select(Plan).where(Plan.case_id == uuid.UUID(case_id))).one()
        assert row.plan == plan and row.next_check_date.isoformat() == plan["next_check_date"]

    got = client.get(f"/health/plan/{case_id}")
    check("getPlan", got, 200)
    assert got.json() == issued.json() and got.headers["X-Plan-Source"] == "generator"


def test_the_saved_plan_is_returned_without_running_the_generator_again(client, scope, generator) -> None:
    case_id = make_case(scope)
    first = post_plan(client, case_id)
    generator.setattr(providers, "generate_plan", lambda **_: pytest.fail("the generator ran again"))

    assert post_plan(client, case_id).json() == first.json()
    assert client.get(f"/health/plan/{case_id}").json() == first.json()
    assert state_and_plans(scope, case_id) == (CaseState.PLAN_ISSUED, 1)


def test_a_healthy_case_has_no_generated_plan(client, scope, generator) -> None:
    case_id = make_case(scope, diagnosis="normal")
    check("createPlan", post_plan(client, case_id), 409)
    check("getPlan", client.get(f"/health/plan/{case_id}"), 409)
    assert state_and_plans(scope, case_id) == (CaseState.CONFIRMED, 0)


@pytest.mark.parametrize(
    ("preference", "key"),
    [("any", "plan.step.contact_kvk"), ("organic", "plan.step.no_organic_option")],
)
def test_a_disease_without_a_pop_treatment_sends_the_farmer_to_the_kvk(
    client, scope, generator, preference, key
) -> None:
    case_id = make_case(scope, diagnosis="downy_mildew")

    issued = post_plan(client, case_id, preference)

    check("createPlan", issued, 200)
    plan = issued.json()["plan"]
    assert [s["text"]["key"] for s in plan["steps"] if s["action"] == "cultural"][-1] == key
    assert not any(s["action"] == "spray" for s in plan["steps"])
    assert plan["preventive"] == []  # preventive_measures.csv has no downy_mildew row


def _broken(**_):
    return SimpleNamespace(plan={"plan_schema_version": "1.1"})


def _raises(**_):
    raise ValueError("boom")


@pytest.mark.parametrize("fake", [_broken, _raises], ids=["invalid plan", "generator raises"])
def test_a_generator_failure_is_500_and_saves_nothing(client, scope, generator, caplog, fake) -> None:
    case_id = make_case(scope)
    generator.setattr(providers, "generate_plan", fake)

    failed = post_plan(client, case_id)

    assert failed.status_code == 500
    assert failed.json() == {
        "error_code": "PLAN_UNAVAILABLE", "message": {"key": "err.plan.unavailable", "params": {}}
    }
    assert state_and_plans(scope, case_id) == (CaseState.CONFIRMED, 0)
    assert case_id in caplog.text
    with scope() as s:  # the answers were rolled back with everything else
        assert s.get(Case, uuid.UUID(case_id)).preference is None


@pytest.mark.parametrize("fake", [_broken, _raises], ids=["invalid plan", "generator raises"])
def test_the_demo_fallback_answers_with_the_stub_plan(client, scope, generator, fake) -> None:
    generator.setenv("PLAN_STUB_FALLBACK", "true")
    get_settings.cache_clear()
    generator.setattr(providers, "generate_plan", fake)
    case_id = make_case(scope)

    issued = post_plan(client, case_id)

    check("createPlan", issued, 200)
    assert issued.headers["X-Plan-Source"] == "stub"
    assert state_and_plans(scope, case_id) == (CaseState.PLAN_ISSUED, 1)


def test_case_history_lists_the_events_in_order(client, scope) -> None:
    case_id = make_case(scope)
    client.post(f"/health/plan/{case_id}", json=REQUEST)

    history = get_case_history(uuid.UUID(case_id), scope)

    assert [e.type for e in history] == ["transition"] * 4 + ["plan", "transition"]
    assert [e.payload["to"] for e in history if e.type == "transition"] == [
        "NEW", "GATED", "PREDICTED", "CONFIRMED", "PLAN_ISSUED"]
    assert history[-2].payload["source"] == "stub" and history[0].time is not None
    with pytest.raises(CaseNotFound):
        get_case_history(uuid.uuid4(), scope)


def test_show_case_script_prints_a_case(seeded_engine, scope) -> None:
    case_id = make_case(scope)
    env_url = seeded_engine.url.render_as_string(hide_password=False).replace("+psycopg", "")

    result = subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "show_case.py"), case_id],
        capture_output=True, text=True, env=os.environ | {"DATABASE_URL": env_url}, check=False,
    )

    assert result.returncode == 0, result.stderr
    assert f"case {case_id}" in result.stdout and "state CONFIRMED" in result.stdout
