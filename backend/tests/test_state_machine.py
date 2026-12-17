"""Case state machine (app/cases/state_machine.py) against a real PostgreSQL.

Uses its own database "krishimitra_test_state_machine" on the DATABASE_URL server
(dropped, recreated and migrated once per run). Start the server first:
docker compose up -d

Most tests run inside a transaction that is rolled back at the end. The
concurrency test needs real commits (two connections), so it cleans up itself.

Test setup puts a case straight into a starting state with add_case(state=...).
That is test data only; app code changes the state through transition().
"""

import threading
import uuid
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, delete, func, select
from sqlalchemy.orm import Session

from app.cases.state_machine import (
    RULES,
    TRANSITIONS,
    CaseNotFound,
    Event,
    InvalidTransition,
    create_case,
    engine_event,
    engine_payload,
    transition,
)
from app.config import get_settings
from app.db.models import Case, CaseEvent, CaseEventType, CaseState, Farmer, Field
from app.db.session import sqlalchemy_url
from app.engine_contract import engine_interface as ei

BACKEND = Path(__file__).resolve().parents[1]
TEST_DB = "krishimitra_test_state_machine"
S = CaseState


# -----------------------------------------------------------------------------
# Fixtures
# -----------------------------------------------------------------------------
@pytest.fixture(scope="module")
def engine() -> Iterator[Engine]:
    admin_url = get_settings().database_url
    server, _, dbname = admin_url.rpartition("/")
    assert dbname != TEST_DB, "DATABASE_URL must not point at the test database"
    with psycopg.connect(admin_url, autocommit=True) as conn:
        conn.execute(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)")
        conn.execute(f"CREATE DATABASE {TEST_DB}")
    url = sqlalchemy_url(f"{server}/{TEST_DB}")
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.attributes["database_url"] = url
    command.upgrade(cfg, "head")
    eng = create_engine(url)
    yield eng
    eng.dispose()


@pytest.fixture
def session(engine: Engine) -> Iterator[Session]:
    """Session inside an outer transaction that is always rolled back."""
    with engine.connect() as conn:
        outer = conn.begin()
        with Session(bind=conn, join_transaction_mode="create_savepoint") as s:
            yield s
        outer.rollback()


# -----------------------------------------------------------------------------
# Helpers
# -----------------------------------------------------------------------------
def add_field(s: Session) -> Field:
    farmer = Farmer(phone=f"+91{uuid.uuid4().int % 10**10:010d}", district="Palakkad")
    s.add(farmer)
    s.flush()
    field = Field(farmer_id=farmer.id, lat=Decimal("10.786"), lon=Decimal("76.654"), area_ha=Decimal("0.5"))
    s.add(field)
    s.flush()
    return field


def add_case(s: Session, state: CaseState) -> Case:
    """Test data: a case already in ``state`` (not through transition())."""
    case = Case(field_id=add_field(s).id, state=state)
    s.add(case)
    s.flush()
    return case


def events_of(s: Session, case_id: uuid.UUID) -> list[CaseEvent]:
    return list(s.scalars(select(CaseEvent).where(CaseEvent.case_id == case_id).order_by(CaseEvent.id)))


def state_in_db(s: Session, case_id: uuid.UUID) -> CaseState:
    s.expire_all()
    return s.scalar(select(Case.state).where(Case.id == case_id))


def engine_state(mode: str = "image") -> "ei.EngineState":
    return ei.EngineState(
        posterior={"blast": 0.9, "normal": 0.1}, asked=(), answers=(), mode=mode, engine_version="test"
    )


# -----------------------------------------------------------------------------
# The table itself
# -----------------------------------------------------------------------------
def test_table_matches_design_doc_rows() -> None:
    """Every row of the design doc's table is there, except T1 (create_case) and T15 (TODO)."""
    rows = {r.row for r in RULES}
    expected = {f"T{n}" for n in range(2, 24)} - {"T9", "T15"}  # T9 shares T8's rule
    assert rows == expected


def test_nothing_leaves_a_terminal_state() -> None:
    assert not [r for r in RULES if r.from_state in (S.CLOSED, S.ESCALATED, S.SUPERSEDED)]


def test_normal_confirm_does_not_close_the_case_yet() -> None:
    """T15 is not decided (DECISIONS.md): no engine/answer event goes CONFIRMED -> CLOSED."""
    assert not [r for r in RULES if r.from_state == S.CONFIRMED and r.to_state == S.CLOSED and r.trigger != "job:auto_close"]


# -----------------------------------------------------------------------------
# Every allowed transition / every blocked one
# -----------------------------------------------------------------------------
@pytest.mark.parametrize("rule", RULES, ids=lambda r: f"{r.row}-{r.from_state}-{r.event}")
def test_allowed_transition_changes_state_and_writes_one_event(session: Session, rule) -> None:
    case = add_case(session, rule.from_state)

    result = transition(session, case.id, rule.event, {"reason": "because", "note": 1})

    assert result.state == rule.to_state
    assert state_in_db(session, case.id) == rule.to_state
    [event] = events_of(session, case.id)
    assert event.type == CaseEventType.transition
    assert event.payload == {
        "from": rule.from_state.value,
        "to": rule.to_state.value,
        "trigger": rule.trigger,
        "event": rule.event.value,
        "reason": "because",
        "note": 1,
    }


BLOCKED = [(state, event) for state in CaseState for event in Event if (state, event) not in TRANSITIONS]


@pytest.mark.parametrize(("state", "event"), BLOCKED, ids=lambda x: str(x))
def test_blocked_transition_raises_and_changes_nothing(session: Session, state: CaseState, event: Event) -> None:
    case = add_case(session, state)
    updated_before = case.updated_at

    with pytest.raises(InvalidTransition) as exc:
        transition(session, case.id, event)

    assert exc.value.state == state and exc.value.event == event
    assert state_in_db(session, case.id) == state
    assert events_of(session, case.id) == []
    assert session.get(Case, case.id).updated_at == updated_before


def test_unknown_case_raises_case_not_found(session: Session) -> None:
    with pytest.raises(CaseNotFound):
        transition(session, uuid.uuid4(), Event.GATE_PASSED)


def test_payload_cannot_overwrite_from_to_trigger(session: Session) -> None:
    case = add_case(session, S.NEW)
    with pytest.raises(ValueError, match="may not set"):
        transition(session, case.id, Event.GATE_PASSED, {"to": "CLOSED"})
    assert state_in_db(session, case.id) == S.NEW
    assert events_of(session, case.id) == []


def test_failed_event_insert_rolls_back_the_state_change(session: Session) -> None:
    """Both or neither: if the event row cannot be written, the state does not change."""
    case_id = add_case(session, S.NEW).id
    with pytest.raises(TypeError, match="JSON serializable"):  # a set is not JSON: the INSERT fails
        transition(session, case_id, Event.GATE_PASSED, {"bad": {1, 2}})
    # transition()'s savepoint was rolled back; the session is still usable, no rollback needed
    assert state_in_db(session, case_id) == S.NEW
    assert events_of(session, case_id) == []


# -----------------------------------------------------------------------------
# Whole paths
# -----------------------------------------------------------------------------
def run_path(s: Session, events: list[Event]) -> tuple[Case, list[CaseState]]:
    case = create_case(s, add_field(s).id)
    seen = [case.state]
    for event in events:
        seen.append(transition(s, case.id, event).state)
    # one transition event per step, plus T1's
    log = events_of(s, case.id)
    assert len(log) == len(events) + 1
    assert [e.payload["to"] for e in log] == [st.value for st in seen]
    assert log[0].payload["from"] is None
    return case, seen


def test_happy_path(session: Session) -> None:
    _, seen = run_path(
        session,
        [Event.GATE_PASSED, Event.CNN_PREDICTED, Event.ENGINE_ASK, Event.ANSWER_CONFIRM,
         Event.PLAN_ISSUED, Event.FOLLOWUP_DUE, Event.FOLLOWUP_DONE],
    )  # fmt: skip
    assert seen == [S.NEW, S.GATED, S.PREDICTED, S.ASKING, S.CONFIRMED, S.PLAN_ISSUED, S.FOLLOW_UP, S.CLOSED]


def test_retake_path(session: Session) -> None:
    _, seen = run_path(
        session,
        [Event.GATE_REFUSED, Event.RETAKE_REFUSED, Event.RETAKE_PASSED, Event.CNN_PREDICTED, Event.ENGINE_CONFIRM],
    )
    assert seen == [S.NEW, S.RETAKE, S.RETAKE, S.GATED, S.PREDICTED, S.CONFIRMED]


def test_escalation_path(session: Session) -> None:
    case, seen = run_path(
        session,
        [Event.GATE_PASSED, Event.CNN_PREDICTED, Event.ENGINE_ASK, Event.ANSWER_ASK, Event.ANSWER_ASK,
         Event.ANSWER_ESCALATE],
    )  # fmt: skip
    assert seen[-1] == S.ESCALATED
    with pytest.raises(InvalidTransition):  # terminal: the farmer cannot escalate again
        transition(session, case.id, Event.FARMER_ESCALATE)


def test_follow_up_escalation_path(session: Session) -> None:
    _, seen = run_path(
        session,
        [Event.GATE_PASSED, Event.CNN_PREDICTED, Event.ENGINE_CONFIRM, Event.PLAN_ISSUED,
         Event.FOLLOWUP_RECEIVED, Event.FOLLOWUP_CONTINUE, Event.FOLLOWUP_DUE, Event.FOLLOWUP_ESCALATE],
    )  # fmt: skip
    assert seen[-4:] == [S.FOLLOW_UP, S.PLAN_ISSUED, S.FOLLOW_UP, S.ESCALATED]


def test_normal_path_stays_confirmed_then_auto_closes(session: Session) -> None:
    """Confirm('normal') -> CONFIRMED. Without T15 it cannot close straight away, and needs no
    plan; the 7-day job (T22) closes it. When the standup decides T15, this test changes."""
    normal = ei.Confirm(disease_id="normal", posterior=0.95, state=engine_state())
    case = create_case(session, add_field(session).id)
    transition(session, case.id, Event.GATE_PASSED)
    transition(session, case.id, Event.CNN_PREDICTED)
    transition(session, case.id, engine_event(normal, after_answer=False), engine_payload(normal))
    assert state_in_db(session, case.id) == S.CONFIRMED

    transition(session, case.id, Event.INACTIVE, {"reason": "inactive_7_days"})
    assert state_in_db(session, case.id) == S.CLOSED
    assert events_of(session, case.id)[-2].payload["disease_id"] == "normal"


# -----------------------------------------------------------------------------
# Engine result -> event
# -----------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("step", "after_answer", "event", "to_state"),
    [
        (ei.Ask("q_shape", 1, engine_state()), False, Event.ENGINE_ASK, S.ASKING),
        (ei.Confirm("blast", 0.9, engine_state()), False, Event.ENGINE_CONFIRM, S.CONFIRMED),
        (ei.Escalate("ood", engine_state()), False, Event.ENGINE_ESCALATE, S.ESCALATED),
        (ei.Ask("q_shape", 2, engine_state()), True, Event.ANSWER_ASK, S.ASKING),
        (ei.Confirm("blast", 0.9, engine_state()), True, Event.ANSWER_CONFIRM, S.CONFIRMED),
        (ei.Escalate("low_confidence", engine_state()), True, Event.ANSWER_ESCALATE, S.ESCALATED),
    ],
    ids=lambda x: type(x).__name__ if not isinstance(x, (bool, Event, CaseState)) else str(x),
)
def test_engine_result_maps_to_state(session: Session, step, after_answer, event, to_state) -> None:
    assert engine_event(step, after_answer=after_answer) == event
    case = add_case(session, S.ASKING if after_answer else S.PREDICTED)
    transition(session, case.id, event, engine_payload(step))
    assert state_in_db(session, case.id) == to_state


def test_symptom_only_ask_records_mode(session: Session) -> None:
    """T9: same move as T8, the event payload says mode = symptom_only."""
    step = ei.Ask("q_shape", 1, engine_state(mode="symptom_only"))
    case = add_case(session, S.PREDICTED)
    transition(session, case.id, engine_event(step, after_answer=False), engine_payload(step))
    assert events_of(session, case.id)[0].payload["mode"] == "symptom_only"


def test_engine_event_rejects_other_objects() -> None:
    with pytest.raises(TypeError):
        engine_event(object(), after_answer=False)


# -----------------------------------------------------------------------------
# Two requests at the same time
# -----------------------------------------------------------------------------
def test_concurrent_transitions_only_one_wins(engine: Engine) -> None:
    """Two sessions answer the same ASKING case at once. The first locks the row; the second
    waits for the lock, then sees CONFIRMED and gets InvalidTransition."""
    with Session(engine) as s:
        case = add_case(s, S.ASKING)
        case_id, farmer_id, created_at = case.id, s.get(Field, case.field_id).farmer_id, case.created_at
        s.commit()

    first_has_lock = threading.Event()
    let_first_commit = threading.Event()
    results: dict[str, object] = {}

    def first() -> None:
        with Session(engine) as s:
            transition(s, case_id, Event.ANSWER_CONFIRM)
            first_has_lock.set()
            let_first_commit.wait(10)
            s.commit()
            results["first"] = "ok"

    def second() -> None:
        with Session(engine) as s:
            try:
                transition(s, case_id, Event.ANSWER_ESCALATE)
                s.commit()
                results["second"] = "ok"
            except InvalidTransition as e:
                results["second"] = e

    t1 = threading.Thread(target=first)
    t1.start()
    assert first_has_lock.wait(10)
    t2 = threading.Thread(target=second)
    t2.start()
    t2.join(0.5)
    try:
        assert t2.is_alive(), "second request should be waiting for the row lock"
    finally:
        let_first_commit.set()
        t1.join(10)
        t2.join(10)

    try:
        assert results["first"] == "ok"
        assert isinstance(results["second"], InvalidTransition)
        assert results["second"].state == S.CONFIRMED
        with Session(engine) as s:
            final = s.get(Case, case_id)
            assert final.state == S.CONFIRMED
            assert final.updated_at > created_at  # trigger set it in the second transaction
            n = s.scalar(select(func.count()).select_from(CaseEvent).where(CaseEvent.case_id == case_id))
            assert n == 1
    finally:
        with Session(engine) as s:
            s.execute(delete(Farmer).where(Farmer.id == farmer_id))  # cascades to field, case, events
            s.commit()
