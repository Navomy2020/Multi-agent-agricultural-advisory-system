"""B6: builds the treatment plan JSON.  Design: docs/design/plan_generator.md.

A pure function: no clock, no database, no randomness.  Every number in a plan comes
from treatments.csv or water_by_crop_age.csv, or from arithmetic on them; a missing value stays missing.

The plan is written in contract v1.1 (docs/contracts/plan.schema.json).
OPEN, for A: spray steps have no ``phi_days`` field, because the schema does not allow one yet.
Until then the number is only in ``phi_warning.params``.
"""

from __future__ import annotations

import csv
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

from engine.context import (
    STAGES,
    SowingDateTooOld,
    crop_stage,
    days_after_sowing,
    duration_group_for,
    load_stages_config,
)

KNOWLEDGE_DIR = Path(__file__).resolve().parents[1]
PLAN_SCHEMA_VERSION = "1.1"
KCC_NUMBER = "1800-180-1551"
PREFERENCES = ("organic", "chemical", "any")
RECHECK_DAY = 7  # always: the follow-up accepts only day 7 or 14 (ENGINE.md section 10)
MAX_FARMER_DAYS = 200  # a larger answer is treated as unknown (Member B, 2026-12-28)
LAST_REPEAT_DAY = 14
AGE_WATER_DISEASES = {"dead_heart", "tungro"}  # their chemical sprays are insecticides (KAU-POP Table 10)
VECTOR_CONTROL = {"tungro"}  # the spray is against the insect that carries the virus (GAPS G30)

Row = Mapping[str, Any]


class NoPlanForNormal(ValueError):
    """A healthy crop gets no plan."""


@dataclass(frozen=True)
class Excluded:
    treatment_id: str
    reason: str
    phi_days: int | None = None  # both are set only for reason "phi"
    days_to_harvest: int | None = None


@dataclass(frozen=True)
class PlanResult:
    plan: dict[str, Any]
    # For logs and tests.  plan["excluded"] has only the reasons the contract has a key for; this has all.
    excluded: list[Excluded]
    step_dates: list[str]  # the date of each entry of plan["steps"], in the same order
    harvest_source: str  # "farmer", "variety", "overdue" (variety, but past its duration) or "unknown"


def load_rows(name: str) -> list[dict[str, str]]:
    """Rows of knowledge/<name>.csv."""
    with (KNOWLEDGE_DIR / f"{name}.csv").open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


# ---- values: a row may come from the CSV (text) or from the database (typed) ----
def _number(row: Row, column: str) -> Decimal | None:
    value = row.get(column)
    return None if value in (None, "") else Decimal(str(value))


def _is_organic(row: Row) -> bool:
    """Empty means unknown, and unknown is never organic."""
    return str(row.get("organic")).lower() == "true"


def _json_number(value: Decimal) -> int | float:
    return int(value) if value == value.to_integral_value() else float(value)


def round_friendly(value: Decimal) -> Decimal:
    """2 significant figures, half up (D3).  A positive value never becomes 0."""
    if value <= 0:
        raise ValueError(f"not a positive amount: {value}")
    return value.quantize(Decimal(1).scaleb(value.adjusted() - 1), rounding=ROUND_HALF_UP)


def _water_by_age(row: Row) -> bool:
    """An insecticide spray without its own volume: its water depends on the crop age."""
    insecticide = row["disease_id"] in AGE_WATER_DISEASES and row["type"] == "chemical"
    return insecticide and row["application"] == "spray" and _number(row, "water_l_per_ha") is None


def water_per_ha(row: Row, das: int | None, water_ages: Sequence[Row]) -> Decimal | None:
    """Litres per ha: the row's own volume, or for an insecticide spray the volume for the crop age.

    KAU-POP p.32 note 4, high volume equipment.  The age ranges are our reading of three printed
    points (GAPS G64).  None if the age is unknown or no range has it.
    """
    if das is None or not _water_by_age(row):
        return _number(row, "water_l_per_ha")
    for ages in water_ages:
        last = _number(ages, "das_to")  # empty = no upper limit
        if int(ages["das_from"]) <= das and (last is None or das <= last):
            return _number(ages, "water_l_per_ha")
    return None


def dose(row: Row, area_ha: Decimal, water_l_per_ha: Decimal | None) -> tuple[Decimal, Decimal | None]:
    """(quantity, water in litres or None) for the whole field.

    Per litre: the water is rounded first, so the strength of the mix stays exact.
    """
    per_ha, per_l = _number(row, "rate_per_ha"), _number(row, "rate_per_l")
    water = None if water_l_per_ha is None else round_friendly(water_l_per_ha * area_ha)
    if per_ha is not None:
        return round_friendly(per_ha * area_ha), water
    if per_l is None or water is None:
        raise ValueError(f"{row['id']}: no quantity can be computed")
    return round_friendly(per_l * water), water


# ---- days to harvest ----
def _plain(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def duration_row(variety: str | None, durations: Sequence[Row]) -> Row | None:
    """The variety's row of KAU-POP Table 3 (p.5-12), or None for a variety that is not in it.

    POP prints a range.  The LOWEST printed number is used, so harvest is assumed early and
    the PHI rule is stricter.  A variety with several ranges also uses the lowest of all:
    Uma "115-120 Punja 120-135" gives 115, Bhadra "120-125 (125-135 for addl. crop)" gives 120.
    ASSUMPTION: the days count from sowing.  Table 3 does not say so.
    """
    wanted = _plain(variety or "")
    for row in durations:
        name, code = _plain(row["variety"]), _plain(row["code"])
        if wanted and wanted in {name, code, name + code}:
            return row
    return None


def harvest_days(
    farmer_days: int | None, stage_das: int | None, variety: str | None, durations: Sequence[Row]
) -> tuple[int | None, str, str | None]:
    """(days to harvest or None, source, page of the duration table or None).

    The farmer's answer always wins over the table.
    """
    if farmer_days is not None:
        known = 0 <= farmer_days <= MAX_FARMER_DAYS
        return (farmer_days, "farmer", None) if known else (None, "unknown", None)
    row = duration_row(variety, durations)
    if row is None or stage_das is None:
        return None, "unknown", None
    left = int(row["duration_min_days"]) - stage_das
    return (left, "variety", row["pop_ref"]) if left >= 0 else (0, "overdue", row["pop_ref"])


def _harvest(today: date, days: int | None, source: str, pop_ref: str | None) -> dict[str, Any]:
    """The plan's ``harvest``.  A crop past its duration has 0 days left, so its date is Day 0."""
    return {
        "date": None if days is None else (today + timedelta(days=days)).isoformat(),
        "days_to_harvest": days,
        "source": "variety_duration" if source in ("variety", "overdue") else source,
        "pop_ref": pop_ref,
    }


# ---- selection ----
def _reason(
    row: Row, *, stage_das: int | None, stage: str | None, days_to_harvest: int | None,
    preference: str, require_review: bool, water_ages: Sequence[Row],
) -> str | None:
    """The first rule (R2 to R7) that removes this row, or None to keep it."""
    per_ha, per_l = _number(row, "rate_per_ha"), _number(row, "rate_per_l")
    low, high, phi = (_number(row, c) for c in ("stage_min", "stage_max", "phi_days"))
    soil, chemical = row["application"] == "soil", row["type"] == "chemical"

    if require_review and not row.get("reviewed_by"):
        return "not_reviewed"
    if per_ha is None and per_l is None:
        return "no_dose"
    if stage_das is not None and (
        (low is not None and stage_das < low) or (high is not None and stage_das > high)
    ):
        return "stage"
    if chemical and soil and stage == "ripening":  # granules only up to booting, KAU-POP p.32 note 2
        return "stage"
    if phi is not None and days_to_harvest is not None and phi > days_to_harvest:
        return "phi"
    if (preference == "organic" and not _is_organic(row)) or (preference == "chemical" and not chemical):
        return "preference"
    if soil:  # the only step texts say "spray"
        return "no_soil_text"
    if per_ha is None and water_per_ha(row, stage_das, water_ages) is None:
        return "volume_missing"
    return None


def select_treatment(rows: Sequence[Row], **conditions: Any) -> tuple[Row | None, list[Excluded]]:
    """The one row to spray (or None), and every other row with the reason it is out."""
    kept: list[Row] = []
    excluded: list[Excluded] = []
    for row in sorted(rows, key=lambda r: r["id"]):
        reason = _reason(row, **conditions)
        if reason is None and kept:
            # R8: chemical and biological are not used together (KAU-POP p.334).
            # R9: the first row by id wins. PLACEHOLDER (D2): POP does not rank products.
            reason = "mixed_family" if row["type"] != kept[0]["type"] else "not_chosen"
        if reason is None:
            kept.append(row)
        else:
            detail = (int(row["phi_days"]), conditions["days_to_harvest"]) if reason == "phi" else ()
            excluded.append(Excluded(row["id"], reason, *detail))
    return (kept[0] if kept else None), excluded


def _message(key: str, **params: Any) -> dict[str, Any]:
    return {"key": key, "params": params}


def _excluded_entries(
    excluded: Sequence[Excluded], rows: Sequence[Row], preference: str
) -> list[dict[str, Any]]:
    """The plan's ``excluded``: only the reasons that the contract has a key for.

    No key: no_dose, not_reviewed, no_soil_text, mixed_family, not_chosen, and "preference"
    when the farmer wants chemical (then the row is out because it is biological).
    """
    keys = {
        "phi": "plan.excluded.phi_too_long",
        "stage": "plan.excluded.not_at_this_stage",
        "volume_missing": "plan.excluded.water_volume_missing",
    }
    if preference == "organic":
        keys["preference"] = "plan.excluded.not_organic"
    by_id = {r["id"]: r for r in rows}
    entries = []
    for e in excluded:
        if e.reason not in keys:
            continue
        params = {"phi_days": e.phi_days, "days_to_harvest": e.days_to_harvest} if e.reason == "phi" else {}
        entries.append({
            "treatment_id": e.treatment_id,
            "product": by_id[e.treatment_id]["product"],
            "reason": _message(keys[e.reason], **params),
            "pop_ref": by_id[e.treatment_id]["pop_ref"],
        })
    return entries


# ---- steps ----
def _spray_step(
    row: Row, day: int, area_ha: Decimal, stage_das: int | None, water_ages: Sequence[Row]
) -> dict[str, Any]:
    das = None if stage_das is None else stage_das + day  # the crop age on the day of this spray
    quantity, water = dose(row, area_ha, water_per_ha(row, das, water_ages))
    phi = _number(row, "phi_days")
    product, unit = row["product"], f"unit.{row['rate_unit']}"
    params: dict[str, Any] = {"day": day, "product": product, "qty": _json_number(quantity), "unit": unit}
    vector = row["disease_id"] in VECTOR_CONTROL
    if water is None:
        key = "plan.step.spray_vector_no_water" if vector else "plan.step.spray_no_water"
    else:
        params["water_l"] = _json_number(water)
        if vector:
            key = "plan.step.spray_vector"
        else:  # the volumes by crop age are for high volume equipment, and the text says so
            key = "plan.step.spray_high_volume" if _water_by_age(row) else "plan.step.spray"
    step = {
        "day_offset": day,
        "action": "spray",
        "treatment_id": row["id"],
        "product": product,
        "quantity": params["qty"],
        "unit": unit,
        "water_l": None if water is None else _json_number(water),
        "phi_warning": None if phi is None else _message("plan.phi.warning", phi_days=int(phi), product=product),
        "pop_ref": row["pop_ref"],
        "text": _message(key, **params),
    }
    if water is None:
        step["water_note"] = _message("plan.water.no_verified_volume")
    return step


def _repeat_day(row: Row, days_to_harvest: int | None) -> int | None:
    """Day of the second spray.  Only if the row has repeat_days (no row has it today)."""
    repeat = _number(row, "repeat_days")
    if repeat is None or repeat > LAST_REPEAT_DAY:
        return None
    if days_to_harvest is not None and (
        days_to_harvest < RECHECK_DAY or repeat + (_number(row, "phi_days") or 0) > days_to_harvest
    ):
        return None
    return int(repeat)


def _stage_repeat_day(
    row: Row, stage_das: int | None, group: str, cfg: Mapping[str, Any], days_to_harvest: int | None
) -> int | None:
    """Day of a second spray that POP ties to a crop stage (``repeat_stage``, an engine stage name).

    NO REAL ROW HAS repeat_stage, and treatments.csv has no such column.  POP p.26 does say "again
    at the boot leaf stage" for stem borer, but the stage config has no boot leaf stage, so that
    has no date.  The config's cut-offs (20/55/90) are still placeholders.
    """
    stage = row.get("repeat_stage")
    if not stage or stage_das is None:
        return None
    index = STAGES.index(stage)
    first_das = 0 if index == 0 else cfg["stage_upper_bounds_das"][group][STAGES[index - 1]] + 1
    day = first_das - stage_das
    if day <= 0:  # the stage has started: Day 0 is already the spray for it
        return None
    if days_to_harvest is not None and day + (_number(row, "phi_days") or 0) > days_to_harvest:
        return None
    return day


def generate_plan(
    *,
    case_id: str,
    disease_id: str,
    area_ha: Decimal,
    sowing_date: date | None,
    today: date,
    days_to_harvest: int | None,
    preference: str,
    treatments: Sequence[Row],
    preventive: Sequence[Row],
    diseases: Sequence[Row],
    variety: str | None = None,
    stages_cfg: Mapping[str, Any] | None = None,
    require_review: bool = False,
    durations: Sequence[Row] | None = None,
    water_ages: Sequence[Row] | None = None,
) -> PlanResult:
    """The plan for one confirmed case, starting today (Day 0).

    ``days_to_harvest`` is the farmer's answer.  If it is None, it is computed from the variety
    (``durations``, by default variety_durations.csv).  If it stays unknown, a treatment is kept
    and a step tells the farmer to check the harvest date (the contract wants it in every such plan).

    ``water_ages`` is water_by_crop_age.csv by default.

    Raises NoPlanForNormal, ValueError for a bad input, and the engine's own errors for a
    sowing date in the future or more than ``max_das`` days ago.
    """
    if disease_id == "normal":
        raise NoPlanForNormal("a healthy crop gets no plan")
    disease = next((d for d in diseases if d["id"] == disease_id), None)
    if disease is None:
        raise ValueError(f"unknown disease: {disease_id!r}")
    if preference not in PREFERENCES:
        raise ValueError(f"unknown preference: {preference!r}")
    if not isinstance(area_ha, Decimal) or not area_ha.is_finite() or area_ha <= 0:
        raise ValueError(f"area_ha must be a positive Decimal: {area_ha!r}")

    stage_das = stage = None
    cfg = dict(stages_cfg) if stages_cfg is not None else load_stages_config()
    group = duration_group_for(variety, cfg)
    if sowing_date is not None:
        stage_das = days_after_sowing(sowing_date, today)
        if stage_das > cfg["max_das"]:
            raise SowingDateTooOld(f"{stage_das} days after sowing exceeds max {cfg['max_das']}")
        stage = crop_stage(stage_das, group, cfg)

    if durations is None:
        durations = load_rows("variety_durations")
    if water_ages is None:
        water_ages = load_rows("water_by_crop_age")
    days_to_harvest, harvest_source, harvest_ref = harvest_days(
        days_to_harvest, stage_das, variety, durations
    )

    rows = [r for r in treatments if r["disease_id"] == disease_id]
    chosen, excluded = select_treatment(
        rows, stage_das=stage_das, stage=stage, days_to_harvest=days_to_harvest,
        preference=preference, require_review=require_review, water_ages=water_ages,
    )

    steps: list[dict[str, Any]] = []
    if harvest_source in ("overdue", "unknown"):
        steps.append({"day_offset": 0, "action": "cultural", "text": _message("plan.step.check_harvest_date")})
    if chosen is not None:
        repeats = {
            _repeat_day(chosen, days_to_harvest),
            _stage_repeat_day(chosen, stage_das, group, cfg, days_to_harvest),
        }
        steps += [
            _spray_step(chosen, day, area_ha, stage_das, water_ages) for day in sorted({0} | (repeats - {None}))
        ]
    else:
        no_organic = preference == "organic" and not any(_is_organic(r) for r in rows)
        key = "plan.step.no_organic_option" if no_organic else "plan.step.contact_kvk"
        steps.append({"day_offset": 0, "action": "cultural", "text": _message(key)})

    next_check = (today + timedelta(days=RECHECK_DAY)).isoformat()
    check: dict[str, Any] = {
        "day_offset": RECHECK_DAY,
        "action": "check",
        "text": _message("plan.recheck.notice", recheck_date=next_check, day=RECHECK_DAY),
    }
    if disease.get("pop_ref"):
        check["pop_ref"] = disease["pop_ref"]
    steps.append(check)
    steps.sort(key=lambda s: s["day_offset"])
    for step in steps:
        step["date"] = (today + timedelta(days=step["day_offset"])).isoformat()

    disclaimer = [_message("disclaimer.draft_pop_2016")]
    if chosen is not None and chosen["type"] == "chemical":
        disclaimer.append(_message("disclaimer.chemical_safety"))

    plan = {
        "plan_schema_version": PLAN_SCHEMA_VERSION,
        "case_id": case_id,
        "disease_id": disease_id,
        "field": {
            "area_ha": _json_number(area_ha),
            "stage_das": stage_das,
            "days_to_harvest": days_to_harvest,
        },
        "harvest": _harvest(today, days_to_harvest, harvest_source, harvest_ref),
        "preference": preference,
        "steps": steps,
        "excluded": _excluded_entries(excluded, rows, preference),
        "preventive": [
            _message(r["text_key"])
            for r in sorted(preventive, key=lambda r: r["id"])
            if r["disease_id"] == disease_id
        ],
        "next_check_date": next_check,
        "disclaimer": disclaimer,
        "kcc_number": KCC_NUMBER,
    }
    return PlanResult(plan, excluded, [s["date"] for s in steps], harvest_source)
