"""POST /health/answer and GET /health/cases/{case_id}: the real endpoints (A, Day 11).

POST /health/answer, in ONE database transaction:

    lock the case row -> must be ASKING (else 409) -> engine_answer() through engine_adapter
    -> save engine_state / posterior -> case_events (answer, question) -> transition()
       ASKING -> ASKING | CONFIRMED | ESCALATED -> reply with the next step

What the app sees when something is wrong (all bodies as in openapi.yaml ``Error``):

=============================================  =====  =====================  ================================
situation                                      HTTP   error_code             message key
=============================================  =====  =====================  ================================
case id unknown                                404    NOT_FOUND              err.not_found
case already decided (CONFIRMED, ESCALATED..)  409    CASE_WRONG_STATE       err.case.already_decided
case in another state (RETAKE, SUPERSEDED..)   409    CASE_WRONG_STATE       err.case_wrong_state
question already answered (a retry)            409    CASE_WRONG_STATE       err.case.question_already_answered
question / option unknown, or not the one      422    VALIDATION_ERROR       err.case.invalid_step
  being asked
=============================================  =====  =====================  ================================

Every 409 carries ``params.get_case`` = "/health/cases/<id>". A lost reply is recovered like
this: the app asks again, gets 409, calls GET /health/cases/<id> and shows ``next``.
(The app already treats CASE_WRONG_STATE as "go and look", so all four use that code.)

GET /health/cases/{case_id} is allowed in every state and changes nothing.
"""

import uuid
from typing import Any

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import engine_adapter
from app.api.diagnose import (
    SessionScope,
    context_error,
    diagnosis_step,
    engine_step_json,
    event,
    question_step,
    retake_step,
    session_scope,
    top3_of,
)
from app.api.errors import ApiError, answer_conflict, not_found, validation
from app.cases.state_machine import engine_event, engine_payload, transition
from app.db.models import Case, CaseEvent, CaseEventType, CaseState
from app.engine_contract import engine_interface as ei
from app.knowledge.repo import PostgresKnowledgeRepo

router = APIRouter()

# States in which the diagnosis (or the hand-over) is already known: answering is pointless.
DECIDED = {CaseState.CONFIRMED, CaseState.PLAN_ISSUED, CaseState.FOLLOW_UP, CaseState.ESCALATED, CaseState.CLOSED}
KNOWN_ESCALATION_REASONS = {"low_confidence", "no_separating_question", "ood", "worsening"}
KCC_NUMBER = "1800-180-1551"  # same number as diagnose.py (DECISIONS.md #13)


class AnswerRequest(BaseModel):
    case_id: uuid.UUID
    question_id: str
    option_id: str


# -----------------------------------------------------------------------------
# "Where does this case stand?": used by GET, and by the 409 recovery
# -----------------------------------------------------------------------------
def escalation_step(session: Session, case: Case) -> dict[str, Any]:
    """The reason is only in the transition event (the engine's state does not keep it)."""
    reason = None
    events = session.scalars(
        select(CaseEvent)
        .where(CaseEvent.case_id == case.id, CaseEvent.type == CaseEventType.transition)
        .order_by(CaseEvent.id.desc())
    )
    for ev in events:
        if ev.payload.get("to") == CaseState.ESCALATED.value:
            reason = ev.payload.get("reason")
            break
    if reason not in KNOWN_ESCALATION_REASONS:
        reason = "low_confidence"  # e.g. "farmer_request": no message key for it yet
    return {"type": "escalation", "reason": {"key": f"esc.reason.{reason}", "params": {}}, "kcc_number": KCC_NUMBER}


def pending_step(session: Session, case: Case) -> dict[str, Any] | None:
    """``next`` of the case view (design doc section 4, last column)."""
    repo = PostgresKnowledgeRepo(session)
    if case.state == CaseState.RETAKE:
        last = session.scalars(
            select(CaseEvent)
            .where(CaseEvent.case_id == case.id, CaseEvent.type == CaseEventType.gate_result)
            .order_by(CaseEvent.id.desc())
        ).first()
        return retake_step(last.payload["reason"] if last else "gate.generic_retake")
    if case.state == CaseState.ASKING:
        state = ei.EngineState.from_dict(case.engine_state)
        return question_step(repo, state.asked[-1], len(state.asked))  # the unanswered one
    if case.state == CaseState.CONFIRMED:
        return diagnosis_step(case.diagnosis, float((case.posterior or {}).get(case.diagnosis, 0.0)))
    if case.state == CaseState.ESCALATED:
        return escalation_step(session, case)
    return None  # PLAN_ISSUED, FOLLOW_UP, CLOSED, SUPERSEDED (and NEW..PREDICTED, never seen)


# -----------------------------------------------------------------------------
# POST /health/answer
# -----------------------------------------------------------------------------
@router.post("/health/answer", tags=["Health"])
def answer_question(body: AnswerRequest, scope: SessionScope = Depends(session_scope)) -> JSONResponse:
    with scope() as session:
        # Lock first: a double tap waits here, then sees the new state and gets the 409.
        case = session.scalars(
            select(Case).where(Case.id == body.case_id).with_for_update().execution_options(populate_existing=True)
        ).one_or_none()
        if case is None:
            raise not_found("case")
        if case.state != CaseState.ASKING:
            key = "err.case.already_decided" if case.state in DECIDED else "err.case_wrong_state"
            raise answer_conflict(key, case.state.value, case.id)

        before = case.posterior
        try:
            step = engine_adapter.engine_answer(session, case, body.question_id, body.option_id)
        except ei.QuestionAlreadyAnswered as exc:  # a retry: the first request did get through
            raise answer_conflict("err.case.question_already_answered", case.state.value, case.id) from exc
        except ei.CaseAlreadyDecided as exc:  # cannot happen (state is ASKING); mapped as the design asks
            raise answer_conflict("err.case.already_decided", case.state.value, case.id) from exc
        except ei.UnknownQuestion as exc:
            raise validation("question_id", "err.case.invalid_step") from exc
        except ei.InvalidOption as exc:
            raise validation("option_id", "err.case.invalid_step") from exc
        except engine_adapter.FieldContextError as exc:  # the field was edited after the photo
            raise context_error(exc) from exc

        case.engine_state = step.state.to_dict()
        case.posterior = step.state.posterior
        case.questions_asked = len(step.state.asked)
        if step.state.posterior != before:  # "not_sure" leaves the belief, and so top3, as it was
            case.top3 = top3_of(step.state.posterior)
        if isinstance(step, ei.Confirm):
            case.diagnosis = step.disease_id
        session.flush()

        event(session, case, CaseEventType.answer,
              {"question_id": body.question_id, "option_id": body.option_id})
        if isinstance(step, ei.Ask):
            event(session, case, CaseEventType.question, {"question_id": step.question_id,
                                                          "question_number": step.question_number})
        transition(session, case.id, engine_event(step, after_answer=True), engine_payload(step))
        session.refresh(case)
        return JSONResponse(engine_step_json(PostgresKnowledgeRepo(session), step))


# -----------------------------------------------------------------------------
# GET /health/cases/{case_id}
# -----------------------------------------------------------------------------
@router.get("/health/cases/{case_id}", tags=["Health"])
def get_case(case_id: uuid.UUID, scope: SessionScope = Depends(session_scope)) -> JSONResponse:
    with scope() as session:
        case = session.get(Case, case_id)
        if case is None:
            raise ApiError(404, "NOT_FOUND", "err.not_found", resource="case")
        return JSONResponse(
            {
                "case_id": str(case.id),
                "field_id": str(case.field_id),
                "state": case.state.value,
                "top3": case.top3 or [],
                "questions_asked": case.questions_asked,
                "diagnosis": case.diagnosis,
                "severity_pct": None if case.severity_pct is None else float(case.severity_pct),
                "next": pending_step(session, case),
                "created_at": case.created_at.isoformat(),
                "updated_at": case.updated_at.isoformat(),
            }
        )
