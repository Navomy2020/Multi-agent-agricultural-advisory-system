"""POST /health/followup (A, Day 14), as openapi.yaml describes it.

One request, ONE transaction:

    lock the case -> same check-in already saved? return the first reply
    -> must be PLAN_ISSUED or FOLLOW_UP (else 409) -> engine_followup() through engine_adapter
    -> save photo, ``followups`` row, event -> move the case with ``transition()``

The engine's ACTION moves the case, not its status (design doc section 3, rows T16-T19):

=============================================  ===========  ==========================================
action                                         case ends    also saved
=============================================  ===========  ==========================================
SWITCH_OR_ESCALATE                             ESCALATED    ``escalations`` row
CONTINUE on the last check-in day              CLOSED
CONTINUE (a check still to come), REPEAT,      PLAN_ISSUED  new ``plans`` row: same plan, new
REMIND                                                      next_check_date
=============================================  ===========  ==========================================

A case in PLAN_ISSUED passes through FOLLOW_UP first (T16), in the same request.

Errors: 404 unknown case; 409 CASE_WRONG_STATE (wrong state, or this day was already submitted
with different answers); 413 photo too large; 422 bad day / answers / photo.

The photo is optional, as in openapi.yaml (FollowupRequest does not require it).
"""

import uuid
from datetime import date, timedelta
from typing import Any

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, StrictBool, StrictInt, ValidationError
from pydantic import Field as BodyField
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import engine_adapter, storage
from app.api.diagnose import (
    Photo,
    SessionScope,
    event,
    msg,
    read_photos,
    session_scope,
    store_photos,
)
from app.api.errors import not_found, validation, wrong_state
from app.cases.state_machine import Event, transition
from app.config import get_settings
from app.db.models import (
    Case,
    CaseEvent,
    CaseEventType,
    CaseImage,
    CaseState,
    Escalation,
    Followup,
    FollowupStatus,
    ImageKind,
    Plan,
)
from app.engine_contract import engine_interface as ei
from app.plans.compat import upgrade_plan

router = APIRouter()

CHECKIN_DAYS = (7, 14)  # openapi.yaml FollowupRequest.day


class FollowupAnswers(BaseModel):
    """openapi.yaml FollowupAnswers. Strict: "yes" is not a boolean and 10.5 is not a percent."""

    model_config = ConfigDict(extra="forbid")

    treatment_applied: StrictBool
    new_lesions_on_new_leaves: StrictBool
    patch_spreading: StrictBool
    pct_hills_affected: StrictInt = BodyField(ge=0, le=100)


def parse_answers(raw: str) -> FollowupAnswers:
    try:
        return FollowupAnswers.model_validate_json(raw)
    except ValidationError as exc:
        loc = exc.errors()[0]["loc"]
        name = str(loc[0]) if loc else "answers"
        key = "err.validation.pct_range" if name == "pct_hills_affected" else "err.validation"
        raise validation(name, key) from exc


def reply(status: str, action: str, next_check_date: str | None) -> JSONResponse:
    """The next action is built from the engine's ACTION (engine/docs/followup_rules.md)."""
    params = {} if next_check_date is None else {"next_check_date": next_check_date}
    return JSONResponse({"status": status, "next_action": msg(f"fu.action.{action.lower()}", **params)})


def saved_reply(session: Session, done: Followup) -> JSONResponse:
    """The reply given the first time. The action and date are in the ``followup`` event."""
    events = session.scalars(
        select(CaseEvent).where(CaseEvent.case_id == done.case_id, CaseEvent.type == CaseEventType.followup)
    )
    first = next(e.payload for e in events if e.payload["followup_id"] == str(done.id))
    return reply(done.status.value, first["action"], first["next_check_date"])


def escalation_packet(session: Session, case: Case, plan: Plan) -> dict[str, Any]:
    """What the expert gets: photos (keys), answers, posterior, plan (schema.sql)."""
    photos = session.scalars(select(CaseImage).where(CaseImage.case_id == case.id).order_by(CaseImage.created_at))
    checkins = session.scalars(select(Followup).where(Followup.case_id == case.id).order_by(Followup.day))
    return {
        "diagnosis": case.diagnosis,
        "posterior": case.posterior,
        "photos": [{"kind": p.kind.value, "storage_key": p.storage_key} for p in photos],
        "followups": [{"day": f.day, "status": f.status.value, "answers": f.answers} for f in checkins],
        "plan": plan.plan,
    }


def repeat_plan(session: Session, case: Case, old: Plan, next_check: date) -> None:
    """T17: a new ``plans`` row (plans are never edited) with the same plan and a new check date.

    Only the column changes. The app counts every step's date from the plan's own
    next_check_date, so changing it inside the JSON would shift the spray dates."""
    plan = upgrade_plan(old.plan, old.created_at.date())  # a "1" plan must keep its own Day 0
    row = Plan(case_id=case.id, plan=plan, plan_schema_version=plan["plan_schema_version"],
               next_check_date=next_check)
    session.add(row)
    session.flush()
    issued = session.scalars(
        select(CaseEvent)
        .where(CaseEvent.case_id == case.id, CaseEvent.type == CaseEventType.plan)
        .order_by(CaseEvent.id.desc())
    ).first()
    # GET /health/plan reads "source" from the newest plan event.
    event(session, case, CaseEventType.plan,
          {"plan_id": str(row.id), "source": issued.payload["source"], "next_check_date": next_check.isoformat()})


def evaluate(
    session: Session, case: Case, day: int, answers: FollowupAnswers, photo: Photo | None, written: list[str]
) -> JSONResponse:
    plan = session.scalars(select(Plan).where(Plan.case_id == case.id).order_by(Plan.created_at.desc())).first()
    if plan is None:  # cannot happen through the API: PLAN_ISSUED is only reached with a plan
        raise wrong_state(case.state.value)

    result = engine_adapter.engine_followup(ei.FollowupInput(day=day, **answers.model_dump()))
    status = result.status.lower()  # DECISIONS.md: the gateway lower-cases the engine's status

    if photo is not None:
        store_photos(session, case, [photo], ImageKind.followup, written)
    row = Followup(case_id=case.id, day=day, answers=answers.model_dump(), status=FollowupStatus(status))
    session.add(row)
    session.flush()

    if case.state == CaseState.PLAN_ISSUED:  # T16: the check-in arrived before the daily job ran
        transition(session, case.id, Event.FOLLOWUP_RECEIVED)

    settings = get_settings()
    escalate = result.action == "SWITCH_OR_ESCALATE"
    finished = result.action == "CONTINUE" and day >= max(settings.followup_days)
    next_check = None if escalate or finished else date.today() + timedelta(days=settings.followup_interval_days)
    next_check_text = None if next_check is None else next_check.isoformat()
    event(session, case, CaseEventType.followup,
          {"followup_id": str(row.id), "day": day, "status": status, "action": result.action,
           "next_check_date": next_check_text})

    if escalate:
        # esc.reason.worsening says the disease is still spreading: only true for WORSENING.
        # Any other reason is shown as the general one by GET /health/cases.
        reason = "worsening" if result.status == "WORSENING" else "followup_not_improving"
        escalation = Escalation(case_id=case.id, packet=escalation_packet(session, case, plan))
        session.add(escalation)
        session.flush()
        event(session, case, CaseEventType.escalation, {"escalation_id": str(escalation.id), "reason": reason})
        transition(session, case.id, Event.FOLLOWUP_ESCALATE, {"reason": reason})
    elif finished:
        transition(session, case.id, Event.FOLLOWUP_DONE)
    else:
        repeat_plan(session, case, plan, next_check)
        transition(session, case.id, Event.FOLLOWUP_CONTINUE)
    return reply(status, result.action, next_check_text)


@router.post("/health/followup", tags=["Health"])
def submit_followup(
    case_id: uuid.UUID = Form(),
    day: int = Form(),
    answers: str = Form(),
    photo: UploadFile | None = File(None),
    scope: SessionScope = Depends(session_scope),
) -> JSONResponse:
    if day not in CHECKIN_DAYS:
        raise validation("day")
    parsed = parse_answers(answers)
    upload = None if photo is None else read_photos([photo])[0]

    written: list[str] = []  # storage keys saved by this request
    try:
        with scope() as session:
            # Lock first: a double tap waits here, then finds the saved check-in.
            case = session.scalars(
                select(Case).where(Case.id == case_id).with_for_update().execution_options(populate_existing=True)
            ).one_or_none()
            if case is None:
                raise not_found("case")
            # Before the state check: the first send may have closed or escalated the case.
            done = session.scalars(
                select(Followup).where(Followup.case_id == case_id, Followup.day == day)
            ).one_or_none()
            if done is not None:
                if done.answers != parsed.model_dump():  # design doc section 4: a day is submitted once
                    raise wrong_state(case.state.value)
                return saved_reply(session, done)
            if case.state not in (CaseState.PLAN_ISSUED, CaseState.FOLLOW_UP):
                raise wrong_state(case.state.value)
            return evaluate(session, case, day, parsed, upload, written)
    except BaseException:
        for key in written:  # rolled back, so the file would be an orphan
            storage.delete(key)
        raise
