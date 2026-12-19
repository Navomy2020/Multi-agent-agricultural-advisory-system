"""One-open-case rule and "is this the same problem?" (app/cases/service.py), real PostgreSQL.

Uses its own database "krishimitra_test_case_service" on the DATABASE_URL server (dropped,
recreated and migrated once per run). Start the server first: docker compose up -d

Most tests run inside a transaction that is rolled back at the end. The concurrency test
needs real commits (two connections), so it cleans up itself.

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
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.cases.service import (
    CaseNotOpen,
    Outcome,
    confirm_case,
    find_open_case,
    start_case,
)
from app.cases.state_machine import CaseNotFound, InvalidTransition
from app.config import get_settings
from app.db.models import CLOSED_CASE_STATES, Case, CaseEvent, CaseState, Farmer, Field
from app.db.session import sqlalchemy_url

BACKEND = Path(__file__).resolve().parents[1]
TEST_DB = "krishimitra_test_case_service"
S = CaseState
OPEN_WAITING = [S.RETAKE, S.ASKING, S.CONFIRMED, S.PLAN_ISSUED, S.FOLLOW_UP]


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


def add_case(s: Session, field_id: uuid.UUID, state: CaseState) -> Case:
    """Test data: a case already in ``state`` (not through transition())."""
    case = Case(field_id=field_id, state=state)
    s.add(case)
    s.flush()
    return case


def events_of(s: Session, case_id: uuid.UUID) -> list[CaseEvent]:
    return list(s.scalars(select(CaseEvent).where(CaseEvent.case_id == case_id).order_by(CaseEvent.id)))


def fresh(s: Session, case_id: uuid.UUID) -> Case:
    s.expire_all()
    return s.get(Case, case_id)


def open_cases(s: Session, field_id: uuid.UUID) -> list[Case]:
    return list(s.scalars(select(Case).where(Case.field_id == field_id, Case.state.not_in(CLOSED_CASE_STATES))))


# -----------------------------------------------------------------------------
# start_case
# -----------------------------------------------------------------------------
def test_first_photo_creates_a_new_case(session: Session) -> None:
    field = add_field(session)

    result = start_case(session, field.id)

    assert result.outcome == Outcome.CREATED
    assert result.case.state == S.NEW and result.case.field_id == field.id
    [event] = events_of(session, result.case.id)
    assert event.payload["from"] is None and event.payload["to"] == "NEW"


def test_second_photo_for_same_field_needs_confirmation(session: Session) -> None:
    field = add_field(session)
    first = start_case(session, field.id).case

    result = start_case(session, field.id)

    assert result.outcome == Outcome.NEEDS_CONFIRMATION
    assert result.case.id == first.id
    assert [c.id for c in open_cases(session, field.id)] == [first.id]  # nothing new created


def test_other_fields_open_case_does_not_count(session: Session) -> None:
    start_case(session, add_field(session).id)
    assert start_case(session, add_field(session).id).outcome == Outcome.CREATED


@pytest.mark.parametrize("closed_state", CLOSED_CASE_STATES, ids=str)
def test_closed_escalated_superseded_cases_are_not_open(session: Session, closed_state: CaseState) -> None:
    field = add_field(session)
    old = add_case(session, field.id, closed_state)

    result = start_case(session, field.id)

    assert result.outcome == Outcome.CREATED
    assert result.case.id != old.id
    assert find_open_case(session, field.id).id == result.case.id


@pytest.mark.parametrize("open_state", [st for st in CaseState if st not in CLOSED_CASE_STATES], ids=str)
def test_every_open_state_counts_as_open(session: Session, open_state: CaseState) -> None:
    field = add_field(session)
    old = add_case(session, field.id, open_state)
    result = start_case(session, field.id)
    assert result.outcome == Outcome.NEEDS_CONFIRMATION and result.case.id == old.id


def test_start_case_for_unknown_field_still_raises(session: Session) -> None:
    """Only the one-open-case error is caught; a missing field (foreign key) is not hidden."""
    with pytest.raises(IntegrityError):
        start_case(session, uuid.uuid4())


# -----------------------------------------------------------------------------
# confirm_case: "Yes, the same problem"
# -----------------------------------------------------------------------------
def test_same_problem_while_asking_stays_asking(session: Session) -> None:
    field = add_field(session)
    old = add_case(session, field.id, S.ASKING)

    result = confirm_case(session, field.id, old.id, same_problem=True)

    assert result.outcome == Outcome.RESUMED and result.case.id == old.id
    assert fresh(session, old.id).state == S.ASKING
    assert events_of(session, old.id) == []  # no state change, no event
    assert len(open_cases(session, field.id)) == 1


def test_same_problem_after_plan_goes_to_follow_up(session: Session) -> None:
    field = add_field(session)
    old = add_case(session, field.id, S.PLAN_ISSUED)

    result = confirm_case(session, field.id, old.id, same_problem=True)

    assert result.outcome == Outcome.RESUMED and result.case.id == old.id
    assert fresh(session, old.id).state == S.FOLLOW_UP
    [event] = events_of(session, old.id)
    assert event.payload["from"] == "PLAN_ISSUED" and event.payload["to"] == "FOLLOW_UP"
    assert event.payload["trigger"] == "api:same_problem" and event.payload["event"] == "same_problem"


@pytest.mark.parametrize("state", [S.RETAKE, S.CONFIRMED, S.FOLLOW_UP], ids=str)
def test_same_problem_in_other_open_states_keeps_the_state(session: Session, state: CaseState) -> None:
    field = add_field(session)
    old = add_case(session, field.id, state)
    result = confirm_case(session, field.id, old.id, same_problem=True)
    assert result.outcome == Outcome.RESUMED
    assert fresh(session, old.id).state == state
    assert events_of(session, old.id) == []


# -----------------------------------------------------------------------------
# confirm_case: "No, a different problem"
# -----------------------------------------------------------------------------
@pytest.mark.parametrize("state", OPEN_WAITING, ids=str)
def test_new_problem_supersedes_old_and_creates_new(session: Session, state: CaseState) -> None:
    field = add_field(session)
    old = add_case(session, field.id, state)

    result = confirm_case(session, field.id, old.id, same_problem=False)

    new = result.case
    assert result.outcome == Outcome.CREATED and new.id != old.id
    old_now = fresh(session, old.id)
    assert old_now.state == S.SUPERSEDED
    assert old_now.superseded_by == new.id
    [event] = events_of(session, old.id)
    assert event.payload["from"] == state.value and event.payload["to"] == "SUPERSEDED"
    assert event.payload["trigger"] == "api:supersede" and event.payload["reason"] == "different_problem"
    assert fresh(session, new.id).state == S.NEW
    assert [c.id for c in open_cases(session, field.id)] == [new.id]


def test_new_problem_is_all_or_nothing(session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    """If creating the new case fails, the old case is NOT left SUPERSEDED (one transaction)."""
    from app.cases import service

    def boom(*_args, **_kwargs):
        raise RuntimeError("database fell over")

    field = add_field(session)
    old = add_case(session, field.id, S.ASKING)
    monkeypatch.setattr(service, "create_case", boom)

    with pytest.raises(RuntimeError):
        confirm_case(session, field.id, old.id, same_problem=False)

    old_now = fresh(session, old.id)
    assert old_now.state == S.ASKING and old_now.superseded_by is None
    assert events_of(session, old.id) == []


# -----------------------------------------------------------------------------
# confirm_case: wrong input
# -----------------------------------------------------------------------------
@pytest.mark.parametrize("same_problem", [True, False])
@pytest.mark.parametrize("closed_state", CLOSED_CASE_STATES, ids=str)
def test_confirm_on_a_case_that_is_no_longer_open_is_refused(
    session: Session, closed_state: CaseState, same_problem: bool
) -> None:
    field = add_field(session)
    old = add_case(session, field.id, closed_state)
    with pytest.raises(CaseNotOpen) as exc:
        confirm_case(session, field.id, old.id, same_problem=same_problem)
    assert exc.value.state == closed_state
    assert open_cases(session, field.id) == []


def test_confirm_with_case_of_another_field_is_refused(session: Session) -> None:
    other = add_case(session, add_field(session).id, S.ASKING)
    field = add_field(session)
    with pytest.raises(CaseNotOpen):
        confirm_case(session, field.id, other.id, same_problem=False)
    assert fresh(session, other.id).state == S.ASKING


def test_confirm_unknown_case(session: Session) -> None:
    with pytest.raises(CaseNotFound):
        confirm_case(session, add_field(session).id, uuid.uuid4(), same_problem=True)


def test_passing_state_cannot_be_superseded(session: Session) -> None:
    """NEW/GATED/PREDICTED only exist inside one request; T21 does not start from them."""
    field = add_field(session)
    old = add_case(session, field.id, S.NEW)
    with pytest.raises(InvalidTransition):
        confirm_case(session, field.id, old.id, same_problem=False)


# -----------------------------------------------------------------------------
# Two starts at the same moment
# -----------------------------------------------------------------------------
def test_two_concurrent_starts_make_exactly_one_open_case(engine: Engine) -> None:
    """Request 1 inserts a case but has not committed. Request 2 does not see it yet, so it
    also inserts; the unique index makes it wait. Request 1 commits; request 2's insert is
    refused, the error is caught, and request 2 returns request 1's case."""
    with Session(engine) as s:
        field = add_field(s)
        field_id, farmer_id = field.id, field.farmer_id
        s.commit()

    first_inserted = threading.Event()
    let_first_commit = threading.Event()
    results: dict[str, object] = {}

    def first() -> None:
        with Session(engine) as s:
            results["first"] = start_case(s, field_id)
            results["first_id"] = results["first"].case.id
            first_inserted.set()
            let_first_commit.wait(10)
            s.commit()

    def second() -> None:
        with Session(engine) as s:
            try:
                r = start_case(s, field_id)
                results["second"], results["second_id"] = r, r.case.id
                s.commit()
            except Exception as e:  # noqa: BLE001 - the test reports any crash
                results["second"] = e

    t1 = threading.Thread(target=first)
    t1.start()
    assert first_inserted.wait(10)
    t2 = threading.Thread(target=second)
    t2.start()
    t2.join(0.5)
    try:
        assert t2.is_alive(), "second request should be waiting on the unique index"
    finally:
        let_first_commit.set()
        t1.join(10)
        t2.join(10)

    try:
        assert results["first"].outcome == Outcome.CREATED
        assert not isinstance(results["second"], Exception), results["second"]
        assert results["second"].outcome == Outcome.NEEDS_CONFIRMATION
        assert results["second_id"] == results["first_id"]
        with Session(engine) as s:
            n_cases = s.scalar(select(func.count()).select_from(Case).where(Case.field_id == field_id))
            assert n_cases == 1
            assert [c.id for c in open_cases(s, field_id)] == [results["first_id"]]
    finally:
        with Session(engine) as s:
            s.execute(delete(Farmer).where(Farmer.id == farmer_id))  # cascades to field, case, events
            s.commit()
