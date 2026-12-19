"""Starting a case: the one-open-case rule and "is this the same problem?" (Day 9).

Design: docs/design/case_state_machine.md, section 5.

In plain words:

* A field may have at most ONE open case. "Open" = any state except CLOSED,
  ESCALATED, SUPERSEDED (``CLOSED_CASE_STATES``). The database enforces this with the
  partial unique index ``uq_cases_one_open_per_field``.
* ``start_case``: the farmer sends a photo for a field.
    - no open case  -> a NEW case is created (outcome ``created``);
    - an open case  -> nothing is created; the app must ask the farmer
      "Is this the same problem?" (outcome ``needs_confirmation`` + the open case).
* ``confirm_case``: the farmer answered.
    - same problem  -> resume the open case (outcome ``resumed``). PLAN_ISSUED moves to
      FOLLOW_UP (the new photo is a check-in); every other state stays as it is.
    - new problem   -> old case -> SUPERSEDED, a new case is created, and
      ``old.superseded_by`` points at it, all or nothing (outcome ``created``).

State changes go through ``transition()`` only. Nothing here commits: the caller
commits once at the end of the request, as with ``transition()``.
"""

import enum
import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.cases.state_machine import CaseNotFound, Event, create_case, transition
from app.db.models import CLOSED_CASE_STATES, Case, CaseState

OPEN_CASE_INDEX = "uq_cases_one_open_per_field"


class Outcome(enum.StrEnum):
    CREATED = "created"  # a new case was made
    NEEDS_CONFIRMATION = "needs_confirmation"  # field has an open case: ask "same problem?"
    RESUMED = "resumed"  # farmer said "same problem": continue the open case


@dataclass(frozen=True)
class CaseResult:
    outcome: Outcome
    case: Case  # the new case, the open case to ask about, or the resumed case


class CaseNotOpen(Exception):
    """confirm_case was given a case that is no longer the open case of this field (it was
    closed, escalated or superseded meanwhile, or belongs to another field). The API maps it
    to HTTP 409 CASE_WRONG_STATE; the app should start again with start_case."""

    def __init__(self, case_id: uuid.UUID, state: CaseState, field_id: uuid.UUID) -> None:
        super().__init__(f"case {case_id} ({state.value}) is not the open case of field {field_id}")
        self.case_id = case_id
        self.state = state
        self.field_id = field_id


def find_open_case(session: Session, field_id: uuid.UUID) -> Case | None:
    """The field's open case, or None. (The unique index guarantees there is at most one.)"""
    return session.scalars(
        select(Case)
        .where(Case.field_id == field_id, Case.state.not_in(CLOSED_CASE_STATES))
        .execution_options(populate_existing=True)
    ).one_or_none()


def start_case(session: Session, field_id: uuid.UUID) -> CaseResult:
    """A photo arrived for ``field_id`` (no case id). Create a case, or say which open case exists.

    Two requests at the same moment: both may see "no open case" and both try to insert.
    The unique index lets only one insert through; the other gets an IntegrityError, which
    we catch, and we return the winner's case as ``needs_confirmation`` instead of crashing.
    """
    existing = find_open_case(session, field_id)
    if existing is not None:
        return CaseResult(Outcome.NEEDS_CONFIRMATION, existing)

    try:
        # Savepoint: if the insert is refused, only this part is undone and the
        # session (and the caller's transaction) stays usable.
        with session.begin_nested():
            case = create_case(session, field_id)
    except IntegrityError as exc:
        if _constraint_name(exc) != OPEN_CASE_INDEX:
            raise  # some other problem (e.g. the field does not exist): not ours to hide
        # The other request committed its case first; the index made us wait for it,
        # so a fresh SELECT now sees it.
        existing = find_open_case(session, field_id)
        if existing is None:  # it was closed again in that split second: extremely rare
            raise
        return CaseResult(Outcome.NEEDS_CONFIRMATION, existing)
    return CaseResult(Outcome.CREATED, case)


def confirm_case(
    session: Session, field_id: uuid.UUID, existing_case_id: uuid.UUID, same_problem: bool
) -> CaseResult:
    """The farmer answered "Is this the same problem?" for ``existing_case_id``.

    Raises CaseNotFound (no such case) or CaseNotOpen (not the open case of this field).
    """
    # Lock the old case first, so a second answer for the same case waits for this one
    # and then sees the new state (it gets CaseNotOpen if we superseded it).
    old = session.scalars(
        select(Case).where(Case.id == existing_case_id).with_for_update().execution_options(populate_existing=True)
    ).one_or_none()
    if old is None:
        raise CaseNotFound(existing_case_id)
    if old.field_id != field_id or old.state in CLOSED_CASE_STATES:
        raise CaseNotOpen(old.id, old.state, field_id)

    if same_problem:
        if old.state == CaseState.PLAN_ISSUED:
            transition(session, old.id, Event.SAME_PROBLEM)  # PLAN_ISSUED -> FOLLOW_UP
        # ASKING stays ASKING (the pending question is in engine_state); other states stay too.
        return CaseResult(Outcome.RESUMED, old)

    # Different problem. All three steps in one savepoint: all saved or none.
    # Order matters: the new case can only exist once the old one is no longer open
    # (unique index), and superseded_by can only point at a row that exists (foreign key).
    with session.begin_nested():
        transition(session, old.id, Event.SUPERSEDED, {"reason": "different_problem"})
        new = create_case(session, field_id)
        old.superseded_by = new.id  # not a state change, so no transition() here
        session.flush()
    return CaseResult(Outcome.CREATED, new)


def _constraint_name(exc: IntegrityError) -> str | None:
    """Name of the constraint/index that refused the write (psycopg 3 puts it in ``diag``)."""
    diag = getattr(exc.orig, "diag", None)
    return getattr(diag, "constraint_name", None)
