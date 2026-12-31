"""POST and GET /health/plan/{case_id} (A, Day 12), as openapi.yaml describes them.

POST issues the plan: stores the two answers on the case, asks the plan provider, checks the
plan against plan.schema.json, saves the ``plans`` row and moves the case CONFIRMED ->
PLAN_ISSUED, all in one transaction. A second POST (PLAN_ISSUED or FOLLOW_UP) returns the
saved plan and changes nothing; its answers are ignored.
GET returns the plan already issued and changes nothing; a plan saved under an older contract
is converted on the way out (app/plans/compat.py).

=================================  ====  ====  ==================
situation                          POST  GET   error_code
=================================  ====  ====  ==================
case id unknown                    404   404   NOT_FOUND
case not CONFIRMED                 409         CASE_WRONG_STATE
diagnosis "normal" (no plan)       409   409   CASE_WRONG_STATE
no plan issued yet                       409   CASE_WRONG_STATE
no valid plan could be made        500         PLAN_UNAVAILABLE
=================================  ====  ====  ==================

The contract has no field that marks a plan as a sample, so the reply carries the HTTP
header ``X-Plan-Source`` (stub | generator) and the body stays exactly as the contract says.
"""

import json
import logging
import uuid
from datetime import date
from typing import Any

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from jsonschema import Draft202012Validator
from pydantic import BaseModel, ConfigDict
from pydantic import Field as BodyField
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.diagnose import SessionScope, event, session_scope
from app.api.errors import not_found, plan_unavailable, wrong_state
from app.cases.state_machine import Event, transition
from app.config import get_settings
from app.contract import CONTRACTS_DIR
from app.db.models import (
    Case,
    CaseEvent,
    CaseEventType,
    CaseState,
    Field,
    Plan,
    PlanPreference,
)
from app.plans.compat import upgrade_plan
from app.plans.provider import PlanProvider, StubPlanProvider, get_plan_provider

logger = logging.getLogger(__name__)
router = APIRouter()

PLAN_SCHEMA = json.loads((CONTRACTS_DIR / "plan.schema.json").read_text(encoding="utf-8"))
PLAN_VALIDATOR = Draft202012Validator(PLAN_SCHEMA, format_checker=Draft202012Validator.FORMAT_CHECKER)


class PlanRequest(BaseModel):
    """openapi.yaml PlanRequest: both fields are required; days_to_harvest may be null."""

    model_config = ConfigDict(extra="forbid")

    preference: PlanPreference
    days_to_harvest: int | None = BodyField(..., ge=0, le=2**31 - 1)  # le: the database column's limit


def plan_reply(plan_id: uuid.UUID, plan: dict[str, Any], source: str) -> JSONResponse:
    return JSONResponse({"plan_id": str(plan_id), "plan": plan}, headers={"X-Plan-Source": source})


def saved_reply(session: Session, case_id: uuid.UUID) -> JSONResponse | None:
    """The plan already issued for the case, or None."""
    row = session.scalars(select(Plan).where(Plan.case_id == case_id).order_by(Plan.created_at.desc())).first()
    if row is None:
        return None
    issued = session.scalars(
        select(CaseEvent)
        .where(CaseEvent.case_id == case_id, CaseEvent.type == CaseEventType.plan)
        .order_by(CaseEvent.id.desc())
    ).first()
    return plan_reply(row.id, upgrade_plan(row.plan, row.created_at.date()), issued.payload["source"])


def build_valid_plan(session: Session, case: Case, body: PlanRequest) -> tuple[dict[str, Any], str]:
    """(plan, source). The plan always passes plan.schema.json; otherwise 500, or the stub if allowed."""
    field = session.get(Field, case.field_id)

    def build(provider: PlanProvider) -> tuple[dict[str, Any], str]:
        plan = provider.build(
            session, case, field, preference=body.preference, days_to_harvest=body.days_to_harvest
        )
        PLAN_VALIDATOR.validate(plan)
        return plan, provider.name

    provider = get_plan_provider()
    try:
        return build(provider)
    except Exception:
        logger.exception("The %s provider made no valid plan for case %s", provider.name, case.id)
        if provider.name == "stub" or not get_settings().plan_stub_fallback:
            raise plan_unavailable() from None
    logger.warning("PLAN_STUB_FALLBACK is on: case %s gets the SAMPLE plan", case.id)
    try:
        return build(StubPlanProvider())
    except Exception:
        logger.exception("The stub fallback failed too for case %s", case.id)
        raise plan_unavailable() from None


@router.post("/health/plan/{case_id}", tags=["Health"])
def create_plan(case_id: uuid.UUID, body: PlanRequest, scope: SessionScope = Depends(session_scope)) -> JSONResponse:
    with scope() as session:
        # Lock first: a double tap waits here, then sees PLAN_ISSUED and gets the saved plan.
        case = session.scalars(
            select(Case).where(Case.id == case_id).with_for_update().execution_options(populate_existing=True)
        ).one_or_none()
        if case is None:
            raise not_found("case")
        if case.state in (CaseState.PLAN_ISSUED, CaseState.FOLLOW_UP):
            saved = saved_reply(session, case_id)
            if saved is not None:
                return saved
        if case.state != CaseState.CONFIRMED or case.diagnosis in (None, "normal"):
            raise wrong_state(case.state.value)

        case.preference = body.preference
        case.days_to_harvest = body.days_to_harvest
        plan, source = build_valid_plan(session, case, body)  # raises: nothing is saved

        row = Plan(case_id=case.id, plan=plan, plan_schema_version=plan["plan_schema_version"],
                   next_check_date=date.fromisoformat(plan["next_check_date"]))
        session.add(row)
        session.flush()
        event(session, case, CaseEventType.plan, {"plan_id": str(row.id), "source": source})
        transition(session, case.id, Event.PLAN_ISSUED)
        return plan_reply(row.id, plan, source)


@router.get("/health/plan/{case_id}", tags=["Health"])
def get_plan(case_id: uuid.UUID, scope: SessionScope = Depends(session_scope)) -> JSONResponse:
    with scope() as session:
        case = session.get(Case, case_id)
        if case is None:
            raise not_found("case")
        saved = saved_reply(session, case_id)
        if saved is None:
            raise wrong_state(case.state.value)
        return saved
