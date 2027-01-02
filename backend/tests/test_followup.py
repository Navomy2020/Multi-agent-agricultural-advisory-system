"""POST /health/followup with real PostgreSQL (seeded), with the stub's rules and with C's.

A case gets its plan through the real plan endpoint; no photo model is involved.
"""

import json
import uuid
from datetime import date, timedelta
from importlib import import_module

import pytest
from photos import good_photo
from sqlalchemy import func, select
from test_plan import REQUEST, check, client, make_case  # noqa: F401  (client is a fixture)

from app import engine_adapter, storage
from app.config import get_settings
from app.db.models import (
    Case,
    CaseEvent,
    CaseEventType,
    CaseImage,
    CaseState,
    Escalation,
    Followup,
    ImageKind,
    Plan,
)

# engine_adapter has put the repo root and docs/contracts on sys.path.
RULES = {
    "stub": import_module("stub_engine").StubEngine().followup,
    "real": import_module("engine.engine").KrishimitraEngine().followup,
}

IMPROVING = {"treatment_applied": True, "new_lesions_on_new_leaves": False,
             "patch_spreading": False, "pct_hills_affected": 10}
STABLE = IMPROVING | {"new_lesions_on_new_leaves": True}
WORSENING = IMPROVING | {"patch_spreading": True}
NOT_TREATED = IMPROVING | {"treatment_applied": False}
# The one place the two rule tables differ (engine/docs/followup_rules.md row 4).
MANY_HILLS = IMPROVING | {"pct_hills_affected": 60}


@pytest.fixture(autouse=True)
def photo_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("PHOTO_DIR", str(tmp_path))
    get_settings.cache_clear()
    yield tmp_path
    monkeypatch.undo()
    get_settings.cache_clear()


@pytest.fixture(params=sorted(RULES))
def rules(request, monkeypatch) -> str:
    monkeypatch.setattr(engine_adapter, "_followup", RULES[request.param])
    return request.param


@pytest.fixture
def planned(client, scope) -> str:  # noqa: F811
    case_id = make_case(scope)
    assert client.post(f"/health/plan/{case_id}", json=REQUEST).status_code == 200
    return case_id


def send(client, case_id, answers=IMPROVING, day=7, photo: bytes | None = None):  # noqa: F811
    data = {"case_id": case_id, "day": str(day),
            "answers": answers if isinstance(answers, str) else json.dumps(answers)}
    files = None if photo is None else {"photo": ("new_leaf.jpg", photo, "image/jpeg")}
    return client.post("/health/followup", data=data, files=files)


def rows(scope, model, case_id: str) -> list:
    with scope() as s:
        return list(s.scalars(select(model).where(model.case_id == uuid.UUID(case_id))))


def state(scope, case_id: str) -> CaseState:
    with scope() as s:
        return s.get(Case, uuid.UUID(case_id)).state


def moves(scope, case_id: str) -> list[str]:
    """The states entered after the plan was issued, from the case_events log."""
    with scope() as s:
        events = s.scalars(
            select(CaseEvent)
            .where(CaseEvent.case_id == uuid.UUID(case_id), CaseEvent.type == CaseEventType.transition)
            .order_by(CaseEvent.id)
        )
        to = [e.payload["to"] for e in events]
    return to[to.index("PLAN_ISSUED") + 1:]


def next_week() -> str:
    return (date.today() + timedelta(days=7)).isoformat()


@pytest.mark.parametrize(
    ("answers", "status", "action", "end"),
    [(IMPROVING, "improving", "continue", CaseState.PLAN_ISSUED),
     (STABLE, "stable", "repeat", CaseState.PLAN_ISSUED),
     (WORSENING, "worsening", "switch_or_escalate", CaseState.ESCALATED),
     (NOT_TREATED, "not_treated", "remind", CaseState.PLAN_ISSUED)],
    ids=["improving", "stable", "worsening", "not_treated"],
)
def test_each_status_on_day_7(client, scope, planned, rules, answers, status, action, end) -> None:  # noqa: F811
    response = send(client, planned, answers)

    check("submitFollowup", response, 200)
    stays_open = end == CaseState.PLAN_ISSUED
    assert response.json() == {
        "status": status,
        "next_action": {"key": f"fu.action.{action}",
                        "params": {"next_check_date": next_week()} if stays_open else {}},
    }
    assert state(scope, planned) == end
    assert moves(scope, planned) == ["FOLLOW_UP", end.value]  # both steps are logged
    [row] = rows(scope, Followup, planned)
    assert (row.day, row.status.value, row.answers) == (7, status, answers)
    assert len(rows(scope, Escalation, planned)) == (0 if stays_open else 1)

    plans = sorted(rows(scope, Plan, planned), key=lambda p: p.created_at)
    assert len(plans) == (2 if stays_open else 1)
    if stays_open:  # same plan, new check date; GET still works and keeps the step dates
        assert plans[1].plan == plans[0].plan and plans[1].next_check_date.isoformat() == next_week()
        got = client.get(f"/health/plan/{planned}")
        check("getPlan", got, 200)
        assert got.json()["plan_id"] == str(plans[1].id) and got.headers["X-Plan-Source"] == "stub"


def test_improving_on_day_14_closes_the_case(client, scope, planned, rules) -> None:  # noqa: F811
    send(client, planned, IMPROVING, day=7)

    response = send(client, planned, IMPROVING, day=14)

    check("submitFollowup", response, 200)
    assert response.json()["next_action"] == {"key": "fu.action.continue", "params": {}}
    assert state(scope, planned) == CaseState.CLOSED
    assert len(rows(scope, Followup, planned)) == 2


def test_day_7_only_closes_on_day_7(client, scope, planned, monkeypatch) -> None:  # noqa: F811
    monkeypatch.setenv("FOLLOWUP_DAYS", "[7]")
    get_settings.cache_clear()

    check("submitFollowup", send(client, planned), 200)

    assert state(scope, planned) == CaseState.CLOSED


def test_stable_on_day_14_escalates(client, scope, planned, rules) -> None:  # noqa: F811
    response = send(client, planned, STABLE, day=14)

    assert response.json()["status"] == "stable"
    assert response.json()["next_action"]["key"] == "fu.action.switch_or_escalate"
    assert state(scope, planned) == CaseState.ESCALATED


def test_many_hills_and_nothing_new(client, scope, planned, rules) -> None:  # noqa: F811
    response = send(client, planned, MANY_HILLS)

    assert response.json()["status"] == {"stub": "worsening", "real": "stable"}[rules]
    assert response.json()["next_action"]["key"] == "fu.action.switch_or_escalate"
    assert state(scope, planned) == CaseState.ESCALATED


@pytest.mark.parametrize(
    ("answers", "reason"),
    [(WORSENING, "esc.reason.worsening"), (MANY_HILLS, "esc.reason.low_confidence")],
    ids=["worsening", "stable"],
)
def test_the_escalated_case_view(client, scope, planned, monkeypatch, answers, reason) -> None:  # noqa: F811
    monkeypatch.setattr(engine_adapter, "_followup", RULES["real"])
    send(client, planned, answers, photo=good_photo())

    view = client.get(f"/health/cases/{planned}")

    check("getCase", view, 200)
    assert view.json()["next"]["reason"]["key"] == reason
    [escalation] = rows(scope, Escalation, planned)
    assert escalation.packet["diagnosis"] == "blast" and escalation.packet["followups"][0]["day"] == 7
    assert [p["kind"] for p in escalation.packet["photos"]] == ["followup"]


def test_a_case_already_in_follow_up(client, scope, planned) -> None:  # noqa: F811
    with scope() as s:  # as the daily job would
        from app.cases.state_machine import Event, transition

        transition(s, uuid.UUID(planned), Event.FOLLOWUP_DUE)

    check("submitFollowup", send(client, planned), 200)

    assert moves(scope, planned) == ["FOLLOW_UP", "PLAN_ISSUED"]


def test_the_adapter_uses_cs_rules() -> None:
    assert engine_adapter._followup.__func__ is RULES["real"].__func__


def test_the_photo_is_stored(client, scope, planned, photo_dir) -> None:  # noqa: F811
    data = good_photo()

    check("submitFollowup", send(client, planned, photo=data), 200)

    [image] = rows(scope, CaseImage, planned)
    assert image.kind == ImageKind.followup and f"{planned}/followup/" in image.storage_key
    assert storage.load(image.storage_key) == data


@pytest.mark.parametrize("answers", [IMPROVING, WORSENING], ids=["stays open", "escalates"])
def test_the_same_check_in_twice(client, scope, planned, photo_dir, answers) -> None:  # noqa: F811
    first = send(client, planned, answers, photo=good_photo())
    before = (state(scope, planned), moves(scope, planned), len(rows(scope, Plan, planned)))

    again = send(client, planned, answers, photo=good_photo())

    check("submitFollowup", again, 200)
    assert again.json() == first.json()
    assert len(rows(scope, Followup, planned)) == 1
    assert len(rows(scope, CaseImage, planned)) == 1
    assert len(list(photo_dir.rglob("*.jpg"))) == 1
    assert (state(scope, planned), moves(scope, planned), len(rows(scope, Plan, planned))) == before


def test_the_same_day_with_other_answers_is_409(client, scope, planned) -> None:  # noqa: F811
    send(client, planned, NOT_TREATED)

    check("submitFollowup", send(client, planned, IMPROVING), 409)

    [row] = rows(scope, Followup, planned)
    assert row.answers == NOT_TREATED


@pytest.mark.parametrize(
    "events_and_diagnosis",
    ["CONFIRMED", "CLOSED", "ESCALATED"],
)
def test_wrong_state_is_409(client, scope, photo_dir, events_and_diagnosis) -> None:  # noqa: F811
    from app.cases.state_machine import Event, transition

    case_id = make_case(scope)
    if events_and_diagnosis != "CONFIRMED":
        client.post(f"/health/plan/{case_id}", json=REQUEST)
        with scope() as s:
            if events_and_diagnosis == "CLOSED":
                transition(s, uuid.UUID(case_id), Event.FOLLOWUP_MISSED)
            else:
                transition(s, uuid.UUID(case_id), Event.FARMER_ESCALATE)

    response = send(client, case_id, photo=good_photo())

    check("submitFollowup", response, 409)
    assert response.json()["error_code"] == "CASE_WRONG_STATE"
    assert rows(scope, Followup, case_id) == [] and rows(scope, CaseImage, case_id) == []
    assert not list(photo_dir.rglob("*.jpg"))


def test_unknown_case_is_404(client) -> None:  # noqa: F811
    check("submitFollowup", send(client, str(uuid.uuid4())), 404)


@pytest.mark.parametrize("day", [10, 0, 21])
def test_a_day_other_than_7_or_14_is_422(client, scope, planned, day) -> None:  # noqa: F811
    check("submitFollowup", send(client, planned, day=day), 422)
    assert state(scope, planned) == CaseState.PLAN_ISSUED and rows(scope, Followup, planned) == []


@pytest.mark.parametrize(
    "answers",
    ["not json", "[]", {}, IMPROVING | {"extra": 1}, IMPROVING | {"pct_hills_affected": 101},
     IMPROVING | {"pct_hills_affected": 2.5}, IMPROVING | {"patch_spreading": "yes"}],
)
def test_bad_answers_are_422(client, scope, planned, answers) -> None:  # noqa: F811
    check("submitFollowup", send(client, planned, answers), 422)
    assert rows(scope, Followup, planned) == []


def test_a_file_that_is_not_a_photo_is_422(client, scope, planned) -> None:  # noqa: F811
    check("submitFollowup", send(client, planned, photo=b"hello"), 422)
    assert rows(scope, Followup, planned) == []


def test_a_failure_saves_nothing_and_leaves_no_file(client, scope, planned, photo_dir, monkeypatch) -> None:  # noqa: F811
    from app.api import followup

    def boom(*_args):
        raise RuntimeError("boom")

    monkeypatch.setattr(followup, "transition", boom)
    with pytest.raises(RuntimeError):
        send(client, planned, photo=good_photo())

    assert rows(scope, Followup, planned) == [] and rows(scope, CaseImage, planned) == []
    assert not list(photo_dir.rglob("*.jpg"))
    with scope() as s:
        assert s.scalar(select(func.count()).select_from(Plan).where(Plan.case_id == uuid.UUID(planned))) == 1
