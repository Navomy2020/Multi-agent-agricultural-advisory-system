"""Tests for knowledge/plan/generator.py (docs/design/plan_generator.md, sections 7 and 8).

    python -m pytest knowledge/tests/test_generator.py      (needs pyyaml, jsonschema; no database)

The real CSV rows are used unless a test says FIXTURE.
"""

import json
import re
import sys
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
import yaml
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from engine.context import (
    SowingDateInFuture,
    SowingDateTooOld,
    crop_stage,
    load_stages_config,
)
from knowledge.plan.generator import (
    PREFERENCES,
    NoPlanForNormal,
    generate_plan,
    load_rows,
    round_friendly,
)

CONTRACTS = ROOT / "docs" / "contracts"
TODAY = date(2026, 12, 20)
TREATMENTS, PREVENTIVE, DISEASES = (load_rows(n) for n in ("treatments", "preventive_measures", "diseases"))
SICK = [d["id"] for d in DISEASES if d["id"] != "normal"]
DRAFT, SAFETY = "disclaimer.draft_pop_2016", "disclaimer.chemical_safety"

SCHEMA = json.loads((CONTRACTS / "plan.schema.json").read_text(encoding="utf-8"))
# D7/S3: accepted as a written diff, not merged yet. Applied here in memory only.
SCHEMA["properties"]["disclaimer"] = {"type": "array", "minItems": 1, "items": {"$ref": "#/$defs/message"}}
VALIDATOR = Draft202012Validator(SCHEMA, format_checker=Draft202012Validator.FORMAT_CHECKER)
KEYS = {
    k: v
    for name in ("message_keys_b.yaml", "message_keys.yaml")
    for k, v in yaml.safe_load((CONTRACTS / name).read_text(encoding="utf-8")).items()
}


def row(treatment_id, **changes):
    """One real row. With changes it is a FIXTURE."""
    return {**next(t for t in TREATMENTS if t["id"] == treatment_id), **changes}


def make(rows=None, disease=None, **over):
    """A plan from the given rows only, or from the whole CSV."""
    args = {
        "case_id": "TEST-0001", "disease_id": disease or rows[0]["disease_id"], "area_ha": Decimal(2),
        "sowing_date": date(2026, 11, 5), "today": TODAY, "days_to_harvest": 70, "preference": "any",
        "treatments": TREATMENTS if rows is None else rows, "preventive": PREVENTIVE, "diseases": DISEASES,
    }
    return generate_plan(**{**args, **over})


def sprays(result):
    return [s for s in result.plan["steps"] if s["action"] == "spray"]


def reasons(result):
    return {e.treatment_id: e.reason for e in result.excluded}


def first_key(result):
    return result.plan["steps"][0]["text"]["key"]


def notices(result):
    return [m["key"] for m in result.plan["disclaimer"]]


# ---- T1: per-hectare chemical row with a harvest interval ---------------------
QUINALPHOS = "tr_dead_heart_07"


@pytest.mark.parametrize(("area", "harvest", "quantity"), [
    ("1.5", 70, 1500), ("0.375", 70, 380), ("1.5", 7, 1500), ("1.5", None, 1500),
], ids=["T1a", "T1b", "T1c", "T1e"])
def test_t1_per_hectare_dose_and_phi_warning(area, harvest, quantity):
    result = make([row(QUINALPHOS)], area_ha=Decimal(area), days_to_harvest=harvest)
    [step] = sprays(result)
    assert (step["quantity"], step["unit"], step["water_l"]) == (quantity, "unit.ml", None)
    assert step["phi_warning"] == {
        "key": "plan.phi.warning", "params": {"phi_days": 7, "product": "Quinalphos 25 EC/AF"}}
    assert step["text"] == {"key": "plan.step.spray_no_water", "params": {
        "day": 0, "product": "Quinalphos 25 EC/AF", "qty": quantity, "unit": "unit.ml"}}


@pytest.mark.parametrize(("over", "reason", "key"), [
    ({"days_to_harvest": 5}, "phi", "plan.step.contact_kvk"),
    ({"preference": "organic"}, "preference", "plan.step.no_organic_option"),
], ids=["T1d", "T1f"])
def test_t1_removed(over, reason, key):
    result = make([row(QUINALPHOS)], area_ha=Decimal("1.5"), **over)
    assert reasons(result) == {QUINALPHOS: reason} and not sprays(result) and first_key(result) == key


# ---- T2: per-litre row --------------------------------------------------------
def test_t2a_fixture_without_water_gives_no_number():
    result = make([row("tr_blast_03", water_l_per_ha="")])
    assert reasons(result) == {"tr_blast_03": "volume_missing"} and not sprays(result)


@pytest.mark.parametrize(("area", "water", "quantity"), [("2", 1000, 10000), ("0.35", 180, 1800)], ids=["T2b", "T2c"])
def test_t2_real_row_rounds_the_water_first(area, water, quantity):
    [step] = sprays(make([row("tr_blast_03")], area_ha=Decimal(area)))
    assert (step["water_l"], step["quantity"], step["unit"]) == (water, quantity, "unit.g")
    assert step["text"]["key"] == "plan.step.spray" and step["text"]["params"]["water_l"] == water


# ---- T3: organic row ----------------------------------------------------------
AZADIRACHTIN = "tr_dead_heart_16"


def test_t3a_fixture_empty_organic_is_not_organic():
    result = make([row(AZADIRACHTIN, organic="")], preference="organic")
    assert reasons(result) == {AZADIRACHTIN: "preference"} and not sprays(result)
    assert first_key(result) == "plan.step.no_organic_option" and len(result.plan["preventive"]) == 4


def test_t3b_real_row_is_chosen_from_the_whole_csv():
    result = make(disease="dead_heart", preference="organic")
    [step] = sprays(result)
    assert (step["treatment_id"], step["quantity"], step["unit"]) == (AZADIRACHTIN, 1500, "unit.ml")
    assert (step["water_l"], step["phi_warning"], step["pop_ref"]) == (None, None, "KAU-POP p.26")
    assert reasons(result)["tr_dead_heart_14"] == reasons(result)["tr_dead_heart_15"] == "volume_missing"


def test_t3c_real_row_is_not_chemical():
    assert reasons(make([row(AZADIRACHTIN)], preference="chemical")) == {AZADIRACHTIN: "preference"}


# ---- rounding and stage -------------------------------------------------------
@pytest.mark.parametrize(("exact", "rounded"), [
    ("1500", "1500"), ("375", "380"), ("262.5", "260"), ("187.5", "190"), ("37.5", "38"), ("6.25", "6.3"),
    ("0.825", "0.83"), ("0.0149", "0.015"), ("10.5", "11"), ("10.49", "10"), ("99.6", "100"), ("0.00001", "0.00001"),
])
def test_rounding(exact, rounded):
    assert round_friendly(Decimal(exact)) == Decimal(rounded)


def test_rounding_error_is_below_5_percent_and_never_zero():
    for n in range(1, 20000):
        exact = Decimal(n) / 1000
        assert 0 < round_friendly(exact) and abs(round_friendly(exact) - exact) / exact < Decimal("0.05")


@pytest.mark.parametrize(("das", "stage"), [
    (20, "seedling"), (21, "vegetative"), (55, "vegetative"), (56, "reproductive"), (90, "reproductive"), (91, "ripening"),
])
def test_granule_rule_follows_the_engine_stage(das, stage):
    cfg = load_stages_config()
    assert crop_stage(das, cfg["default_duration_group"], cfg) == stage
    result = make([row("tr_dead_heart_01")], sowing_date=TODAY - timedelta(days=das))
    assert result.plan["field"]["stage_das"] == das
    assert reasons(result) == {"tr_dead_heart_01": "stage" if stage == "ripening" else "no_soil_text"}


def test_the_variety_chooses_the_stage_bounds():
    cfg = load_stages_config()  # FIXTURE bounds and variety
    cfg["variety_duration_group"] = {"Quick": "short"}
    cfg["stage_upper_bounds_das"]["short"] = {"seedling": 5, "vegetative": 10, "reproductive": 15}
    granule = [row("tr_dead_heart_01")]
    assert reasons(make(granule, stages_cfg=cfg, variety="quick")) == {"tr_dead_heart_01": "stage"}
    assert reasons(make(granule, stages_cfg=cfg)) == {"tr_dead_heart_01": "no_soil_text"}


def test_sowing_date_unknown_future_or_too_old():
    result = make([row("tr_blast_01", stage_min="60")], sowing_date=None)  # FIXTURE stage_min
    assert result.plan["field"]["stage_das"] is None and sprays(result)
    with pytest.raises(SowingDateInFuture):
        make(disease="blast", sowing_date=TODAY + timedelta(days=1))
    with pytest.raises(SowingDateTooOld):
        make(disease="blast", sowing_date=TODAY - timedelta(days=load_stages_config()["max_das"] + 1))


# ---- the other reasons --------------------------------------------------------
@pytest.mark.parametrize(("low", "high", "kept"), [("45", "45", True), ("46", "", False), ("", "44", False)])
def test_fixture_stage_range_is_inclusive(low, high, kept):  # the crop is 45 days old
    result = make([row("tr_blast_01", stage_min=low, stage_max=high)])
    assert reasons(result) == ({} if kept else {"tr_blast_01": "stage"})


def test_soil_rows_are_never_sprayed():
    soil = {t["id"] for t in TREATMENTS if t["application"] == "soil"}
    assert soil
    for disease in SICK:
        for preference in PREFERENCES:
            assert not soil & {s["treatment_id"] for s in sprays(make(disease=disease, preference=preference))}
    result = make(disease="dead_heart", preference="chemical")
    assert reasons(result)["tr_dead_heart_01"] == "no_soil_text"
    assert sprays(result)[0]["treatment_id"] == "tr_dead_heart_02"


def test_no_dose_mixed_family_and_not_chosen():
    result = make(disease="blast")
    assert sprays(result)[0]["treatment_id"] == "tr_blast_01"
    assert reasons(result) == {
        "tr_blast_02": "no_dose", "tr_blast_03": "mixed_family", "tr_blast_04": "no_soil_text",
        "tr_blast_05": "not_chosen", "tr_blast_06": "not_chosen", "tr_blast_07": "not_chosen",
        "tr_blast_08": "no_dose", "tr_blast_09": "not_chosen"}


def test_reviewed_only_mode():
    rows = [row("tr_blast_01"), row("tr_blast_05", reviewed_by="FIXTURE")]
    result = make(rows, require_review=True)
    assert reasons(result) == {"tr_blast_01": "not_reviewed"}
    assert sprays(result)[0]["treatment_id"] == "tr_blast_05"


# ---- disclaimer ---------------------------------------------------------------
def test_disclaimer_has_the_safety_text_only_with_a_chemical_step():
    assert notices(make(disease="blast", preference="chemical")) == [DRAFT, SAFETY]
    assert notices(make(disease="blast", preference="organic")) == [DRAFT]
    assert notices(make(disease="downy_mildew")) == [DRAFT]
    # chemical rows exist but none is selected
    assert notices(make(disease="tungro", days_to_harvest=0)) == [DRAFT]


# ---- every disease and preference ---------------------------------------------
@pytest.mark.parametrize("harvest", [None, 70, 5, 0])
@pytest.mark.parametrize("preference", PREFERENCES)
@pytest.mark.parametrize("disease", SICK)
def test_every_plan_is_valid(disease, preference, harvest):
    result = make(disease=disease, preference=preference, days_to_harvest=harvest)
    plan = result.plan
    assert [e.message for e in VALIDATOR.iter_errors(plan)] == []
    assert make(disease=disease, preference=preference, days_to_harvest=harvest) == result

    csv_rows = {t["id"]: t for t in TREATMENTS if t["disease_id"] == disease}
    used = {s["treatment_id"] for s in sprays(result)}
    assert sorted([*used, *(e.treatment_id for e in result.excluded)]) == sorted(csv_rows)
    for step in sprays(result):
        assert step["pop_ref"] == csv_rows[step["treatment_id"]]["pop_ref"]
    chemical = any(csv_rows[i]["type"] == "chemical" for i in used)
    assert notices(result) == ([DRAFT, SAFETY] if chemical else [DRAFT])
    assert not any(m["key"].startswith("disclaimer.") for m in plan["preventive"])

    # every message key is declared, with exactly the params it declares
    messages = [s["text"] for s in plan["steps"]] + plan["preventive"] + plan["disclaimer"]
    messages += [s["phi_warning"] for s in sprays(result) if s["phi_warning"]]
    for m in messages:
        assert m["key"] in KEYS, m["key"]
        assert set(m["params"]) == set(KEYS[m["key"]]["params"]), m["key"]


@pytest.mark.parametrize("disease", ["downy_mildew", "bacterial_panicle_blight", "hispa", "bacterial_leaf_streak"])
def test_diseases_without_a_usable_row(disease):
    result = make(disease=disease)
    assert [(s["action"], s["day_offset"]) for s in result.plan["steps"]] == [("cultural", 0), ("check", 7)]
    assert first_key(result) == "plan.step.contact_kvk"
    assert first_key(make(disease=disease, preference="organic")) == "plan.step.no_organic_option"


def test_tungro_text_says_the_spray_is_against_the_insect():
    result = make(disease="tungro")
    assert first_key(result) == "plan.step.spray_vector_no_water"
    entry = KEYS["plan.step.spray_vector_no_water"]
    assert "against the green leafhopper that carries the virus" in entry["en"]
    assert "does not act against the virus" in entry["en"]
    assert set(re.findall(r"\{(\w+)\}", entry["en"])) == set(entry["params"])


def test_normal_and_bad_inputs_are_refused():
    with pytest.raises(NoPlanForNormal):
        make(disease="normal")
    for bad in ({"disease": "nope"}, {"preference": "magic"}, {"area_ha": Decimal(0)}, {"area_ha": 1.5},
                {"days_to_harvest": -1}):
        with pytest.raises(ValueError):
            make(**{"disease": "blast", **bad})


# ---- schedule -----------------------------------------------------------------
@pytest.mark.parametrize(("harvest", "day"), [(None, 7), (70, 7), (7, 7), (5, 5), (0, 0)])
def test_recheck_day(harvest, day):
    plan = make(disease="blast", days_to_harvest=harvest).plan
    check = plan["steps"][-1]
    assert (check["action"], check["day_offset"]) == ("check", day)
    assert plan["next_check_date"] == (TODAY + timedelta(days=day)).isoformat()
    assert check["text"]["params"] == {"recheck_date": plan["next_check_date"], "day": day}


@pytest.mark.parametrize(("repeat", "harvest", "days"), [
    ("10", None, [0, 10]), ("10", 17, [0, 10]), ("10", 16, [0]), ("15", 70, [0]), ("5", 6, [0]), ("", 70, [0]),
])
def test_fixture_repeat_spray(repeat, harvest, days):  # FIXTURE phi_days: 7 with repeat 10, else 0
    result = make([row("tr_dead_heart_06", repeat_days=repeat, phi_days="7" if repeat == "10" else "0")],
                  days_to_harvest=harvest)
    assert [s["day_offset"] for s in sprays(result)] == days
    assert [s["text"]["params"]["day"] for s in sprays(result)] == days
