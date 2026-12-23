"""Where treatment plans come from. Chosen by the PLAN_PROVIDER setting.

* ``stub`` (default): docs/contracts/plan_sample_blast.json with the case_id filled in.
  SAMPLE ONLY: whatever the diagnosis or the farmer's answers, it is the blast example.
* ``generator``: member B's treatment generator. Not connected yet. To connect it, write
  ``GeneratorPlanProvider.build`` (below) and remove its ``__init__``; then set
  PLAN_PROVIDER=generator. The endpoint does not change.
"""

import json
from typing import Any, Protocol

from sqlalchemy.orm import Session

from app.config import get_settings
from app.contract import CONTRACTS_DIR
from app.db.models import Case, Field, PlanPreference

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


class GeneratorPlanProvider:
    name = "generator"

    def __init__(self) -> None:
        raise RuntimeError("PLAN_PROVIDER=generator, but member B's generator is not connected yet")


def get_plan_provider() -> PlanProvider:
    providers = {"stub": StubPlanProvider, "generator": GeneratorPlanProvider}
    return providers[get_settings().plan_provider]()
