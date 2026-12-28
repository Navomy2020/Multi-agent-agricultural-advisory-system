"""B6: builds the treatment plan JSON.  Design: docs/design/plan_generator.md.

A pure function: no clock, no database, no randomness.  Every number in a plan comes
from treatments.csv or from arithmetic on it; a missing value stays missing.

``disclaimer`` is a LIST (D7/S3, accepted 2026-12-28).  docs/contracts/plan.schema.json
still has one object there, so do not connect this to the backend before that change merges.
"""

from __future__ import annotations

import csv
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

from engine.context import (
    SowingDateTooOld,
    crop_stage,
    days_after_sowing,
    duration_group_for,
    load_stages_config,
)

KNOWLEDGE_DIR = Path(__file__).resolve().parents[1]
KCC_NUMBER = "1800-180-1551"
PREFERENCES = ("organic", "chemical", "any")
RECHECK_DAY = 7
LAST_REPEAT_DAY = 14
VECTOR_CONTROL = {"tungro"}  # the spray is against the insect that carries the virus (GAPS G30)

Row = Mapping[str, Any]


class NoPlanForNormal(ValueError):
    """A healthy crop gets no plan."""


@dataclass(frozen=True)
class Excluded:
    treatment_id: str
    reason: str


@dataclass(frozen=True)
class PlanResult:
    plan: dict[str, Any]
    excluded: list[Excluded]  # for logs and tests; not part of the plan JSON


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


def dose(row: Row, area_ha: Decimal) -> tuple[Decimal, Decimal | None]:
    """(quantity, water in litres or None) for the whole field.

    Per litre: the water is rounded first, so the strength of the mix stays exact.
    """
    per_ha, per_l = _number(row, "rate_per_ha"), _number(row, "rate_per_l")
    water_per_ha = _number(row, "water_l_per_ha")
    water = None if water_per_ha is None else round_friendly(water_per_ha * area_ha)
    if per_ha is not None:
        return round_friendly(per_ha * area_ha), water
    if per_l is None or water is None:
        raise ValueError(f"{row['id']}: no quantity can be computed")
    return round_friendly(per_l * water), water


# ---- selection ----
def _reason(
    row: Row, *, stage_das: int | None, stage: str | None, days_to_harvest: int | None,
    preference: str, require_review: bool,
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
    if per_ha is None and _number(row, "water_l_per_ha") is None:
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
            excluded.append(Excluded(row["id"], reason))
    return (kept[0] if kept else None), excluded


# ---- steps ----
def _message(key: str, **params: Any) -> dict[str, Any]:
    return {"key": key, "params": params}


def _spray_step(row: Row, day: int, area_ha: Decimal) -> dict[str, Any]:
    quantity, water = dose(row, area_ha)
    phi = _number(row, "phi_days")
    product, unit = row["product"], f"unit.{row['rate_unit']}"
    params: dict[str, Any] = {"day": day, "product": product, "qty": _json_number(quantity), "unit": unit}
    if row["disease_id"] in VECTOR_CONTROL:
        key = "plan.step.spray_vector_no_water"
    elif water is None:
        key = "plan.step.spray_no_water"
    else:
        key = "plan.step.spray"
        params["water_l"] = _json_number(water)
    return {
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
) -> PlanResult:
    """The plan for one confirmed case, starting today (Day 0).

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
    if days_to_harvest is not None and days_to_harvest < 0:
        raise ValueError(f"days_to_harvest must not be negative: {days_to_harvest}")

    stage_das = stage = None
    if sowing_date is not None:
        cfg = dict(stages_cfg) if stages_cfg is not None else load_stages_config()
        stage_das = days_after_sowing(sowing_date, today)
        if stage_das > cfg["max_das"]:
            raise SowingDateTooOld(f"{stage_das} days after sowing exceeds max {cfg['max_das']}")
        stage = crop_stage(stage_das, duration_group_for(variety, cfg), cfg)

    rows = [r for r in treatments if r["disease_id"] == disease_id]
    chosen, excluded = select_treatment(
        rows, stage_das=stage_das, stage=stage, days_to_harvest=days_to_harvest,
        preference=preference, require_review=require_review,
    )

    steps: list[dict[str, Any]] = []
    if chosen is not None:
        steps.append(_spray_step(chosen, 0, area_ha))
        repeat = _repeat_day(chosen, days_to_harvest)
        if repeat is not None:
            steps.append(_spray_step(chosen, repeat, area_ha))
    else:
        no_organic = preference == "organic" and not any(_is_organic(r) for r in rows)
        key = "plan.step.no_organic_option" if no_organic else "plan.step.contact_kvk"
        steps.append({"day_offset": 0, "action": "cultural", "text": _message(key)})

    recheck = RECHECK_DAY if days_to_harvest is None else min(RECHECK_DAY, days_to_harvest)
    next_check = (today + timedelta(days=recheck)).isoformat()
    check: dict[str, Any] = {
        "day_offset": recheck,
        "action": "check",
        "text": _message("plan.recheck.notice", recheck_date=next_check, day=recheck),
    }
    if disease.get("pop_ref"):
        check["pop_ref"] = disease["pop_ref"]
    steps.append(check)
    steps.sort(key=lambda s: s["day_offset"])

    disclaimer = [_message("disclaimer.draft_pop_2016")]
    if chosen is not None and chosen["type"] == "chemical":
        disclaimer.append(_message("disclaimer.chemical_safety"))

    plan = {
        "plan_schema_version": "1",
        "case_id": case_id,
        "disease_id": disease_id,
        "field": {
            "area_ha": _json_number(area_ha),
            "stage_das": stage_das,
            "days_to_harvest": days_to_harvest,
        },
        "preference": preference,
        "steps": steps,
        "preventive": [
            _message(r["text_key"])
            for r in sorted(preventive, key=lambda r: r["id"])
            if r["disease_id"] == disease_id
        ],
        "next_check_date": next_check,
        "disclaimer": disclaimer,
        "kcc_number": KCC_NUMBER,
    }
    return PlanResult(plan, excluded)
