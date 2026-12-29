"""Plans saved under contract "1" are still returned, in the 1.1 shape (app/plans/compat.py)."""

import copy
import json
import uuid
from datetime import date

import pytest
from jsonschema import Draft202012Validator
from sqlalchemy import select
from test_plan import check, client, make_case  # noqa: F401  (client is a fixture)

from app.api.plan import PLAN_VALIDATOR
from app.db.models import CaseEvent, CaseEventType, Plan
from app.plans.compat import upgrade_plan

# plan_sample_blast.json as it was under contract "1": exactly what the stub provider saved.
OLD_PLAN = json.loads("""{
  "plan_schema_version": "1", "case_id": "SAMPLE-NOT-FOR-USE-0001", "disease_id": "blast",
  "field": {"area_ha": 2, "stage_das": 45, "days_to_harvest": 70}, "preference": "chemical",
  "steps": [
    {"day_offset": 0, "action": "spray", "treatment_id": "tr_blast_01", "product": "Isoprothiolane 40 EC",
     "quantity": 1500, "unit": "unit.ml", "water_l": null, "phi_warning": null, "pop_ref": "KAU-POP p.35",
     "text": {"key": "plan.step.spray_no_water",
              "params": {"day": 0, "product": "Isoprothiolane 40 EC", "qty": 1500, "unit": "unit.ml"}}},
    {"day_offset": 7, "action": "check",
     "text": {"key": "plan.recheck.notice", "params": {"recheck_date": "2026-12-11", "day": 7}}}
  ],
  "preventive": [{"key": "plan.prev.blast.seed_treatment", "params": {}}],
  "next_check_date": "2026-12-11",
  "disclaimer": {"key": "disclaimer.chemical_safety", "params": {}},
  "kcc_number": "1800-180-1551"
}""")
SAVED_ON = date(2026, 12, 20)


def old_plan(**changes) -> dict:
    return copy.deepcopy(OLD_PLAN) | changes


def assert_valid(plan: dict) -> None:
    assert [e.message for e in PLAN_VALIDATOR.iter_errors(plan)] == []


def test_the_old_plan_is_not_valid_as_it_is() -> None:
    assert not Draft202012Validator(PLAN_VALIDATOR.schema).is_valid(OLD_PLAN)


@pytest.mark.parametrize("version", ["1", "1.0"])
def test_an_old_plan_is_converted(version) -> None:
    saved = old_plan(plan_schema_version=version)
    before = copy.deepcopy(saved)

    plan = upgrade_plan(saved, SAVED_ON)

    assert_valid(plan)
    assert saved == before  # the stored object is not touched
    assert plan["plan_schema_version"] == "1.1"
    assert plan["disclaimer"] == [OLD_PLAN["disclaimer"]]
    assert [s["date"] for s in plan["steps"]] == ["2026-12-04", "2026-12-11"]  # from next_check_date
    assert plan["steps"][0]["water_note"]["key"] == "plan.water.no_verified_volume"
    assert plan["harvest"] == {"date": "2027-02-12", "days_to_harvest": 70, "source": "farmer", "pop_ref": None}
    assert "excluded" not in plan


def test_without_a_check_step_the_saved_day_is_day_0() -> None:
    plan = upgrade_plan(old_plan(steps=OLD_PLAN["steps"][:1]), SAVED_ON)
    assert_valid(plan)
    assert plan["steps"][0]["date"] == "2026-12-20"


def test_an_unknown_harvest_adds_the_check_step_once() -> None:
    saved = old_plan(field=OLD_PLAN["field"] | {"days_to_harvest": None})

    plan = upgrade_plan(saved, SAVED_ON)

    assert_valid(plan)
    assert plan["harvest"]["source"] == "unknown" and plan["harvest"]["date"] is None
    keys = [s["text"]["key"] for s in plan["steps"]]
    assert keys.count("plan.step.check_harvest_date") == 1 and keys[0] == "plan.step.check_harvest_date"
    again = upgrade_plan(plan | {"plan_schema_version": "1", "disclaimer": plan["disclaimer"]}, SAVED_ON)
    assert [s["text"]["key"] for s in again["steps"]] == keys


def test_a_water_volume_gets_no_note() -> None:
    saved = old_plan()
    saved["steps"][0]["water_l"] = 500
    plan = upgrade_plan(saved, SAVED_ON)
    assert_valid(plan)
    assert "water_note" not in plan["steps"][0]


def test_a_current_plan_is_left_alone() -> None:
    current = upgrade_plan(old_plan(), SAVED_ON)
    assert upgrade_plan(current, SAVED_ON) is current


def test_get_returns_a_plan_saved_as_version_1(client, scope) -> None:  # noqa: F811
    case_id = make_case(scope)
    client.post(f"/health/plan/{case_id}", json={"preference": "chemical", "days_to_harvest": 70})
    with scope() as s:  # put the row back to what Day 12 saved
        row = s.scalars(select(Plan).where(Plan.case_id == uuid.UUID(case_id))).one()
        row.plan = old_plan(case_id=case_id)
        row.plan_schema_version = "1"
        assert s.scalar(select(CaseEvent.id).where(
            CaseEvent.case_id == uuid.UUID(case_id), CaseEvent.type == CaseEventType.plan))

    got = client.get(f"/health/plan/{case_id}")

    check("getPlan", got, 200)
    assert got.json()["plan"]["plan_schema_version"] == "1.1"
    assert_valid(got.json()["plan"])
    with scope() as s:  # reading does not rewrite the row
        assert s.scalars(select(Plan).where(Plan.case_id == uuid.UUID(case_id))).one().plan["plan_schema_version"] == "1"
