"""POST and GET /health/plan/{case_id}, and the case history, with real PostgreSQL (seeded).

Cases are put straight into the state each test needs, so no photo or model is involved.
"""

import os
import subprocess
import sys
import uuid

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
from app.db.models import Case, CaseState, Plan, PlanPreference
from app.main import app
from app.plans.provider import get_plan_provider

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


def test_a_second_post_is_409_and_issues_nothing(client, scope) -> None:
    case_id = make_case(scope)
    client.post(f"/health/plan/{case_id}", json=REQUEST)

    again = client.post(f"/health/plan/{case_id}", json=REQUEST)

    check("createPlan", again, 409)
    assert again.json()["message"]["params"] == {"state": "PLAN_ISSUED"}
    assert state_and_plans(scope, case_id) == (CaseState.PLAN_ISSUED, 1)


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


def test_the_generator_is_selected_by_config_and_says_it_is_not_there(monkeypatch) -> None:
    monkeypatch.setenv("PLAN_PROVIDER", "generator")
    get_settings.cache_clear()
    try:
        with pytest.raises(RuntimeError, match="not connected"):
            get_plan_provider()
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()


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
