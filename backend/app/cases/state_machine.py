"""Case state machine (A5). Design: docs/design/case_state_machine.md.

How to use it, in plain words:

* ``TRANSITIONS`` is the ONE table of allowed moves: (from state, event) -> to state.
  An *event* is "what just happened" (the gate passed, the engine asked, ...).
* ``transition(session, case_id, event, payload)`` is the ONLY code that changes
  ``cases.state``. It
    1. locks the case row (SELECT ... FOR UPDATE), so a second request for the
       same case waits until the first one has finished,
    2. looks up (current state, event) in the table; not there -> InvalidTransition,
    3. sets the new state and writes one ``case_events`` row of type ``transition``,
       inside a savepoint: both are saved, or neither is.
  It does NOT commit. The caller commits once at the end of the request, so one
  request can run several transitions (NEW -> GATED -> PREDICTED -> ASKING) in one
  transaction, as the design doc section 3.1 asks.
* ``engine_event(step, after_answer=...)`` turns an engine result (Ask / Confirm /
  Escalate) into the event to pass to ``transition``.

The one-open-case rule and the "is this the same problem?" flow (Day 9) live in
``app/cases/service.py``; they also change state only through ``transition``.
"""

import enum
import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Case, CaseEvent, CaseEventType, CaseState
from app.engine_contract import engine_interface as ei


class InvalidTransition(Exception):
    """The case is not in a state where this event is allowed. The API maps it to HTTP 409
    (error_code CASE_WRONG_STATE, see design doc section 4)."""

    def __init__(self, case_id: uuid.UUID, state: CaseState, event: "Event") -> None:
        super().__init__(f"case {case_id}: event {event.value!r} is not allowed in state {state.value}")
        self.case_id = case_id
        self.state = state
        self.event = event


class CaseNotFound(Exception):
    """No case with this id. The API maps it to HTTP 404."""


class Event(enum.StrEnum):
    """What happened to the case. Each name says it in words; the table below says what it does."""

    GATE_PASSED = "gate_passed"
    GATE_REFUSED = "gate_refused"
    RETAKE_PASSED = "retake_passed"
    RETAKE_REFUSED = "retake_refused"
    CNN_PREDICTED = "cnn_predicted"
    ENGINE_ASK = "engine_ask"  # engine.start() returned Ask
    ENGINE_CONFIRM = "engine_confirm"  # engine.start() returned Confirm
    ENGINE_ESCALATE = "engine_escalate"  # engine.start() returned Escalate
    ANSWER_ASK = "answer_ask"  # engine.answer() returned Ask
    ANSWER_CONFIRM = "answer_confirm"  # engine.answer() returned Confirm
    ANSWER_ESCALATE = "answer_escalate"  # engine.answer() returned Escalate
    PLAN_ISSUED = "plan_issued"
    FOLLOWUP_DUE = "followup_due"  # daily job: check date reached
    FOLLOWUP_RECEIVED = "followup_received"  # check-in arrived before the job ran
    FOLLOWUP_CONTINUE = "followup_continue"  # REPEAT, REMIND, or CONTINUE with a check still to come
    FOLLOWUP_DONE = "followup_done"  # CONTINUE on the last check-in
    FOLLOWUP_ESCALATE = "followup_escalate"  # SWITCH_OR_ESCALATE
    FARMER_ESCALATE = "farmer_escalate"  # farmer pressed "talk to an expert"
    SAME_PROBLEM = "same_problem"  # farmer sent a new photo and said "Yes, the same problem"
    SUPERSEDED = "superseded"  # farmer said "No, a different problem"
    INACTIVE = "inactive"  # daily job: 7 days without activity
    FOLLOWUP_MISSED = "followup_missed"  # daily job: no check-in 7 days after it was due


@dataclass(frozen=True)
class Rule:
    """One allowed move. ``row`` is the row number in the design doc's table (T2, T3, ...)."""

    row: str
    from_state: CaseState
    event: Event
    to_state: CaseState
    trigger: str  # written into the event payload (design doc section 6)


S = CaseState
# States where the farmer waits; these are the ones T20 (escalate) and T21 (supersede) start from.
WAITING = (S.RETAKE, S.ASKING, S.CONFIRMED, S.PLAN_ISSUED, S.FOLLOW_UP)

# fmt: off
RULES: tuple[Rule, ...] = (
    # row    from            event                     to              trigger
    Rule("T2",  S.NEW,         Event.GATE_PASSED,        S.GATED,        "gate"),
    Rule("T3",  S.NEW,         Event.GATE_REFUSED,       S.RETAKE,       "gate"),
    Rule("T4",  S.RETAKE,      Event.RETAKE_REFUSED,     S.RETAKE,       "api:retake"),
    Rule("T5",  S.RETAKE,      Event.RETAKE_PASSED,      S.GATED,        "api:retake"),
    Rule("T6",  S.GATED,       Event.CNN_PREDICTED,      S.PREDICTED,    "engine"),
    Rule("T7",  S.PREDICTED,   Event.ENGINE_CONFIRM,     S.CONFIRMED,    "engine"),
    Rule("T8",  S.PREDICTED,   Event.ENGINE_ASK,         S.ASKING,       "engine"),  # also T9 (symptom-only mode)
    Rule("T10", S.PREDICTED,   Event.ENGINE_ESCALATE,    S.ESCALATED,    "engine"),
    Rule("T11", S.ASKING,      Event.ANSWER_ASK,         S.ASKING,       "api:answer"),
    Rule("T12", S.ASKING,      Event.ANSWER_CONFIRM,     S.CONFIRMED,    "api:answer"),
    Rule("T13", S.ASKING,      Event.ANSWER_ESCALATE,    S.ESCALATED,    "api:answer"),
    Rule("T14", S.CONFIRMED,   Event.PLAN_ISSUED,        S.PLAN_ISSUED,  "api:plan"),
    # T15 (CONFIRMED -> CLOSED for a Confirm('normal'), no plan) is left out on purpose:
    # TODO(standup): not decided in DECISIONS.md yet (design doc section 8). Until then a
    # 'normal' case stays CONFIRMED and is closed by the 7-day job (T22).
    Rule("T16", S.PLAN_ISSUED, Event.FOLLOWUP_DUE,       S.FOLLOW_UP,    "job:followup_due"),
    Rule("T16", S.PLAN_ISSUED, Event.FOLLOWUP_RECEIVED,  S.FOLLOW_UP,    "api:followup"),
    Rule("T16", S.PLAN_ISSUED, Event.SAME_PROBLEM,       S.FOLLOW_UP,    "api:same_problem"),
    Rule("T17", S.FOLLOW_UP,   Event.FOLLOWUP_CONTINUE,  S.PLAN_ISSUED,  "api:followup"),
    Rule("T18", S.FOLLOW_UP,   Event.FOLLOWUP_DONE,      S.CLOSED,       "api:followup"),
    Rule("T19", S.FOLLOW_UP,   Event.FOLLOWUP_ESCALATE,  S.ESCALATED,    "api:followup"),
    *(Rule("T20", s, Event.FARMER_ESCALATE, S.ESCALATED,  "api:escalate") for s in WAITING),
    *(Rule("T21", s, Event.SUPERSEDED,      S.SUPERSEDED, "api:supersede") for s in WAITING),
    *(Rule("T22", s, Event.INACTIVE,        S.CLOSED,     "job:auto_close")
      for s in (S.RETAKE, S.ASKING, S.CONFIRMED)),
    *(Rule("T23", s, Event.FOLLOWUP_MISSED, S.CLOSED,     "job:auto_close")
      for s in (S.PLAN_ISSUED, S.FOLLOW_UP)),
)
# fmt: on

# The same table as a dict, for lookups: (from state, event) -> rule.
TRANSITIONS: dict[tuple[CaseState, Event], Rule] = {(r.from_state, r.event): r for r in RULES}
assert len(TRANSITIONS) == len(RULES), "two rules for the same (state, event)"

# Keys transition() writes itself; callers may not override them through payload.
_RESERVED_KEYS = {"from", "to", "trigger", "event"}


def create_case(session: Session, field_id: uuid.UUID) -> Case:
    """T1: a new case starts in NEW, with its first ``transition`` event (from = null).

    Does not commit. Does not check for an open case: call it through
    ``service.start_case`` / ``service.confirm_case``. If a second open case slips
    through, the index uq_cases_one_open_per_field refuses it (IntegrityError).
    """
    case = Case(field_id=field_id, state=CaseState.NEW)
    session.add(case)
    session.flush()  # gets case.id from the database
    session.add(
        CaseEvent(
            case_id=case.id,
            type=CaseEventType.transition,
            payload={"from": None, "to": CaseState.NEW.value, "trigger": "api:diagnose", "event": None, "reason": None},
        )
    )
    session.flush()
    return case


def transition(
    session: Session, case_id: uuid.UUID, event: Event, payload: dict[str, Any] | None = None
) -> Case:
    """Move the case on ``event``; the only way to change ``cases.state``.

    ``payload`` is extra information for the event row, e.g. ``{"reason": "ood"}``.
    Raises CaseNotFound or InvalidTransition; then nothing is changed.
    Does not commit; the row lock is held until the caller's transaction ends.
    """
    extra = dict(payload or {})
    if clash := _RESERVED_KEYS & extra.keys():
        raise ValueError(f"payload may not set {sorted(clash)}")

    # 1. Lock the row. A second transaction asking for the same lock waits here until the
    #    first commits, and then reads the NEW state (populate_existing makes SQLAlchemy use
    #    the fresh row instead of a copy it may already hold in memory).
    case = session.scalars(
        select(Case).where(Case.id == case_id).with_for_update().execution_options(populate_existing=True)
    ).one_or_none()
    if case is None:
        raise CaseNotFound(case_id)

    # 2. Check the table.
    rule = TRANSITIONS.get((case.state, event))
    if rule is None:
        raise InvalidTransition(case_id, case.state, event)

    # 3. Change the state and write the event: both or neither (savepoint).
    #    updated_at is set by the database trigger trg_cases_upd on every UPDATE.
    with session.begin_nested():
        case.state = rule.to_state
        session.add(
            CaseEvent(
                case_id=case.id,
                type=CaseEventType.transition,
                payload={
                    "from": rule.from_state.value,
                    "to": rule.to_state.value,
                    "trigger": rule.trigger,
                    "event": event.value,
                    "reason": extra.pop("reason", None),
                    **extra,
                },
            )
        )
    session.refresh(case, ["updated_at"])
    return case


def engine_event(step: "ei.Ask | ei.Confirm | ei.Escalate", *, after_answer: bool) -> Event:
    """Engine result -> event (design doc section 3.2): Ask -> ASKING, Confirm -> CONFIRMED,
    Escalate -> ESCALATED. ``after_answer`` is False for engine.start() (case is PREDICTED)
    and True for engine.answer() (case is ASKING).

    Confirm('normal') maps to CONFIRMED like any other disease: T15 is not decided yet.
    """
    if isinstance(step, ei.Ask):
        return Event.ANSWER_ASK if after_answer else Event.ENGINE_ASK
    if isinstance(step, ei.Confirm):
        return Event.ANSWER_CONFIRM if after_answer else Event.ENGINE_CONFIRM
    if isinstance(step, ei.Escalate):
        return Event.ANSWER_ESCALATE if after_answer else Event.ENGINE_ESCALATE
    raise TypeError(f"not an engine result: {type(step).__name__}")


def engine_payload(step: "ei.Ask | ei.Confirm | ei.Escalate") -> dict[str, Any]:
    """Short facts about the engine result for the transition event (reason, mode, ...)."""
    if isinstance(step, ei.Ask):
        return {"question_id": step.question_id, "mode": step.state.mode}
    if isinstance(step, ei.Confirm):
        return {"disease_id": step.disease_id}
    if isinstance(step, ei.Escalate):
        return {"reason": step.reason}
    raise TypeError(f"not an engine result: {type(step).__name__}")
