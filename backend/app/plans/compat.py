"""Plans saved under plan contract "1", returned in the 1.1 shape (A).

The ``plans`` row is never rewritten: the conversion happens when a plan is read.
"""

import copy
from datetime import date, timedelta
from typing import Any

CURRENT_VERSION = "1.1"
OLD_VERSIONS = ("1", "1.0")


def upgrade_plan(plan: dict[str, Any], issued_on: date) -> dict[str, Any]:
    """``plan`` in the 1.1 shape.  Any other version than "1" / "1.0" is returned as it is.

    ``issued_on`` (the day the row was saved) is Day 0 only if the plan's check step cannot say.
    ``excluded`` is not added: an old plan does not say what was left out.
    """
    if plan.get("plan_schema_version") not in OLD_VERSIONS:
        return plan
    new = copy.deepcopy(plan)
    new["plan_schema_version"] = CURRENT_VERSION

    if isinstance(new["disclaimer"], dict):
        new["disclaimer"] = [new["disclaimer"]]

    # Day 0 as the app has worked it out so far: next_check_date minus the check step's day.
    check = next((s for s in new["steps"] if s["action"] == "check"), None)
    day_0 = issued_on if check is None else (
        date.fromisoformat(new["next_check_date"]) - timedelta(days=check["day_offset"])
    )

    for step in new["steps"]:
        step.setdefault("date", (day_0 + timedelta(days=step["day_offset"])).isoformat())
        if step["action"] == "spray" and step.get("water_l") is None:
            step["water_l"] = None
            step.setdefault("water_note", {"key": "plan.water.no_verified_volume", "params": {}})

    # "1" did not record a source; its only harvest number was labelled as the farmer's.
    days = new["field"]["days_to_harvest"]
    new["harvest"] = {
        "date": None if days is None else (day_0 + timedelta(days=days)).isoformat(),
        "days_to_harvest": days,
        "source": "unknown" if days is None else "farmer",
        "pop_ref": None,
    }
    # The contract: an unknown harvest date always comes with the step that says to check it.
    if days is None and not any(s["text"]["key"] == "plan.step.check_harvest_date" for s in new["steps"]):
        new["steps"].insert(0, {
            "day_offset": 0,
            "date": day_0.isoformat(),
            "action": "cultural",
            "text": {"key": "plan.step.check_harvest_date", "params": {}},
        })
    return new
