"""POST and GET /health/plan/{case_id} (A, Day 12), as openapi.yaml describes them.

POST issues the plan: stores the two answers on the case, asks the plan provider, saves the
``plans`` row and moves the case CONFIRMED -> PLAN_ISSUED, all in one transaction.
GET returns the plan already issued and changes nothing; a plan saved under an older contract
is converted on the way out (app/plans/compat.py).

=================================  ====  ====  ==================
situation                          POST  GET   error_code
=================================  ====  ====  ==================
case id unknown                    404   404   NOT_FOUND
case not CONFIRMED                 409         CASE_WRONG_STATE
diagnosis "normal" (no plan)       409   409   CASE_WRONG_STATE
no plan issued yet                       409   CASE_WRONG_STATE
=================================  ====  ====  ==================

The contract has no field that marks a plan as a sample, so the reply carries the HTTP
header ``X-Plan-Source`` (stub | generator) and the body stays exactly as the contract says.
"""

import json
import uuid
from datetime import date
from typing import Any

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from jsonschema import Draft202012Validator
from pydantic import BaseModel, ConfigDict
from pydantic import Field as BodyField
from sqlalchemy import select

from app.api.diagnose import SessionScope, event, session_scope
from app.api.errors import not_found, wrong_state
from app.cases.state_machine import Event, transition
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
from app.plans.provider import get_plan_provider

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


@router.post("/health/plan/{case_id}", tags=["Health"])
def create_plan(case_id: uuid.UUID, body: PlanRequest, scope: SessionScope = Depends(session_scope)) -> JSONResponse:
    with scope() as session:
        # Lock first: a double tap waits here, then sees PLAN_ISSUED and gets the 409.
        case = session.scalars(
            select(Case).where(Case.id == case_id).with_for_update().execution_options(populate_existing=True)
        ).one_or_none()
        if case is None:
            raise not_found("case")
        if case.state != CaseState.CONFIRMED or case.diagnosis in (None, "normal"):
            raise wrong_state(case.state.value)

        case.preference = body.preference
        case.days_to_harvest = body.days_to_harvest
        provider = get_plan_provider()
        plan = provider.build(
            session, case, session.get(Field, case.field_id),
            preference=body.preference, days_to_harvest=body.days_to_harvest,
        )
        PLAN_VALIDATOR.validate(plan)  # a plan that breaks the schema is a server bug: 500, nothing saved

        row = Plan(case_id=case.id, plan=plan, plan_schema_version=plan["plan_schema_version"],
                   next_check_date=date.fromisoformat(plan["next_check_date"]))
        session.add(row)
        session.flush()
        event(session, case, CaseEventType.plan, {"plan_id": str(row.id), "source": provider.name})
        transition(session, case.id, Event.PLAN_ISSUED)
        return plan_reply(row.id, plan, provider.name)


@router.get("/health/plan/{case_id}", tags=["Health"])
def get_plan(case_id: uuid.UUID, scope: SessionScope = Depends(session_scope)) -> JSONResponse:
    with scope() as session:
        case = session.get(Case, case_id)
        if case is None:
            raise not_found("case")
        row = session.scalars(
            select(Plan).where(Plan.case_id == case_id).order_by(Plan.created_at.desc())
        ).first()
        if row is None:
            raise wrong_state(case.state.value)
        issued = session.scalars(
            select(CaseEvent)
            .where(CaseEvent.case_id == case_id, CaseEvent.type == CaseEventType.plan)
            .order_by(CaseEvent.id.desc())
        ).first()
        return plan_reply(row.id, upgrade_plan(row.plan, row.created_at.date()), issued.payload["source"])
