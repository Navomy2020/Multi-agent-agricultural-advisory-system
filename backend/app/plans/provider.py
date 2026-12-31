"""Where treatment plans come from. Chosen by the PLAN_PROVIDER setting.

* ``stub`` (default): docs/contracts/plan_sample_blast.json with the case_id filled in.
  SAMPLE ONLY: whatever the diagnosis or the farmer's answers, it is the blast example.
* ``generator``: member B's treatment generator (knowledge/plan/generator.py), fed with the
  field and the confirmed disease from the database and B's seeded treatment tables.
"""

import json
from datetime import date
from typing import Any, Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import engine_path  # noqa: F401  (repo root on sys.path; keep before "knowledge" imports)
from app.config import get_settings
from app.contract import CONTRACTS_DIR
from app.db.models import (
    Case,
    Disease,
    Field,
    PlanPreference,
    PreventiveMeasure,
    Treatment,
)
from knowledge.plan.generator import generate_plan

SAMPLE_PLAN_PATH = CONTRACTS_DIR / "plan_sample_blast.json"


class PlanProvider(Protocol):
    name: str

    def build(
        self, session: Session, case: Case, field: Field, *,
        preference: PlanPreference, days_to_harvest: int | None,
    ) -> dict[str, Any]:
        """A plan in the shape of docs/contracts/plan.schema.json."""
        ...


class StubPlanProvider:
    name = "stub"

    def build(
        self, session: Session, case: Case, field: Field, *,
        preference: PlanPreference, days_to_harvest: int | None,
    ) -> dict[str, Any]:
        plan = json.loads(SAMPLE_PLAN_PATH.read_text(encoding="utf-8"))
        plan["case_id"] = str(case.id)
        return plan


def _rows(session: Session, model: type) -> list[Any]:
    """Every row of a knowledge table as a column-name -> value mapping, as the generator reads them."""
    return list(session.execute(select(model.__table__)).mappings())


class GeneratorPlanProvider:
    name = "generator"

    def build(
        self, session: Session, case: Case, field: Field, *,
        preference: PlanPreference, days_to_harvest: int | None,
    ) -> dict[str, Any]:
        return generate_plan(
            case_id=str(case.id),
            disease_id=case.diagnosis,
            area_ha=field.area_ha,
            sowing_date=field.sowing_date,
            variety=field.variety,
            today=date.today(),
            days_to_harvest=days_to_harvest,
            preference=preference.value,
            treatments=_rows(session, Treatment),
            preventive=_rows(session, PreventiveMeasure),
            diseases=_rows(session, Disease),
        ).plan


def get_plan_provider() -> PlanProvider:
    providers = {"stub": StubPlanProvider, "generator": GeneratorPlanProvider}
    return providers[get_settings().plan_provider]()
