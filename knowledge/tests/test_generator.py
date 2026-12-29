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


@pytest.mark.parametrize(("area", "harvest", "quantity", "water"), [  # day 45: 300 l/ha, KAU-POP p.32 note 4
    ("1.5", 70, 1500, 450), ("0.375", 70, 380, 110), ("1.5", 7, 1500, 450), ("1.5", None, 1500, 450),
], ids=["T1a", "T1b", "T1c", "T1e"])
def test_t1_per_hectare_dose_and_phi_warning(area, harvest, quantity, water):
    result = make([row(QUINALPHOS)], area_ha=Decimal(area), days_to_harvest=harvest)
    [step] = sprays(result)
    assert (step["quantity"], step["unit"], step["water_l"]) == (quantity, "unit.ml", water)
    assert step["phi_warning"] == {
        "key": "plan.phi.warning", "params": {"phi_days": 7, "product": "Quinalphos 25 EC/AF"}}
    assert step["text"] == {"key": "plan.step.spray_high_volume", "params": {
        "day": 0, "product": "Quinalphos 25 EC/AF", "qty": quantity, "unit": "unit.ml", "water_l": water}}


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
    messages += [s["water_note"] for s in sprays(result) if s["water_l"] is None]
    messages += [e["reason"] for e in plan["excluded"]]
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
    assert first_key(result) == "plan.step.spray_vector"
    entry = KEYS["plan.step.spray_vector"]
    assert "against the green leafhopper that carries the virus" in entry["en"]
    assert "does not act against the virus" in entry["en"]
    assert set(re.findall(r"\{(\w+)\}", entry["en"])) == set(entry["params"])


def test_normal_and_bad_inputs_are_refused():
    with pytest.raises(NoPlanForNormal):
        make(disease="normal")
    for bad in ({"disease": "nope"}, {"preference": "magic"}, {"area_ha": Decimal(0)}, {"area_ha": 1.5}):
        with pytest.raises(ValueError):
            make(**{"disease": "blast", **bad})


# ---- schedule -----------------------------------------------------------------
@pytest.mark.parametrize(("harvest", "day"), [(None, 7), (70, 7), (7, 7), (5, 7), (0, 7)])
def test_recheck_is_always_day_7(harvest, day):  # the follow-up accepts only day 7 or 14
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


# ---- days to harvest (part 2) -------------------------------------------------
DURATIONS = load_rows("variety_durations")
CHECK_HARVEST = "plan.step.check_harvest_date"


def keys(result):
    return [s["text"]["key"] for s in result.plan["steps"]]


def valid(result):
    return [e.message for e in VALIDATOR.iter_errors(result.plan)] == []


def test_variety_table_uses_the_lowest_printed_number_and_has_no_ambiguous_name():
    names = [n for r in DURATIONS for n in (r["variety"], r["code"]) if n]
    plain = [re.sub(r"[^a-z0-9]", "", n.lower()) for n in names]
    assert len(DURATIONS) == 92 and len(set(plain)) == len(plain)
    for r in DURATIONS:
        assert int(r["duration_min_days"]) == min(map(int, re.findall(r"\d+", r["duration_printed"])))
        assert re.fullmatch(r"KAU-POP p\.([5-9]|1[0-2])", r["pop_ref"])


@pytest.mark.parametrize(("variety", "das", "days", "source"), [
    ("Uma", 100, 15, "variety"),  # printed 115-120, Punja 120-135: the lowest is 115
    ("uma (mo 16)", 100, 15, "variety"), ("MO-16", 100, 15, "variety"), ("Vyttila 1", 100, 15, "variety"),
    ("Uma", 115, 0, "variety"), ("Uma", 116, 0, "overdue"),
    ("Not a variety", 100, None, "unknown"), (None, 100, None, "unknown"), ("", 100, None, "unknown"),
])
def test_days_to_harvest_from_the_variety(variety, das, days, source):
    result = make(disease="blast", variety=variety, days_to_harvest=None, sowing_date=TODAY - timedelta(days=das))
    assert (result.plan["field"]["days_to_harvest"], result.harvest_source) == (days, source)
    assert (CHECK_HARVEST in keys(result)) == (source != "variety") and valid(result)


@pytest.mark.parametrize(("farmer", "days", "source"), [
    (0, 0, "farmer"), (60, 60, "farmer"), (200, 200, "farmer"), (201, None, "unknown"), (-1, None, "unknown"),
])
def test_the_farmers_number_wins_and_a_bad_number_is_unknown(farmer, days, source):
    result = make(disease="blast", variety="Uma", days_to_harvest=farmer)  # Uma alone would give 70
    assert (result.plan["field"]["days_to_harvest"], result.harvest_source) == (days, source)
    assert (CHECK_HARVEST in keys(result)) == (source == "unknown") and valid(result)


def test_phi_drops_a_treatment_near_the_computed_harvest():
    rows = [row("tr_dead_heart_06"), row(QUINALPHOS)]  # PHI 3 and 7 days
    result = make(rows, variety="Uma", days_to_harvest=None, sowing_date=TODAY - timedelta(days=110))  # 5 days left
    assert [s["treatment_id"] for s in sprays(result)] == ["tr_dead_heart_06"]
    [out] = result.excluded
    assert (out.treatment_id, out.reason, out.phi_days, out.days_to_harvest) == (QUINALPHOS, "phi", 7, 5)


def test_unknown_variety_keeps_the_treatment_and_warns_first():
    result = make([row(QUINALPHOS)], variety="Not a variety", days_to_harvest=None)
    assert keys(result) == [CHECK_HARVEST, "plan.step.spray_high_volume", "plan.recheck.notice"]
    assert result.plan["field"]["days_to_harvest"] is None and not result.excluded and valid(result)


def test_crop_past_its_duration_drops_phi_rows_and_warns():
    result = make([row(QUINALPHOS)], variety="Uma", days_to_harvest=None, sowing_date=TODAY - timedelta(days=130))
    assert reasons(result) == {QUINALPHOS: "phi"} and valid(result)
    assert keys(result) == [CHECK_HARVEST, "plan.step.contact_kvk", "plan.recheck.notice"]


def test_every_treatment_dropped_by_phi_still_gives_a_valid_plan():
    result = make([row("tr_dead_heart_06"), row(QUINALPHOS)], days_to_harvest=2)
    assert set(reasons(result).values()) == {"phi"} and valid(result)
    assert keys(result) == ["plan.step.contact_kvk", "plan.recheck.notice"]


def test_blast_and_dead_heart_plans_from_the_whole_csv():
    blast = make(disease="blast", variety="Jyothi", days_to_harvest=None)
    assert valid(blast) and sprays(blast)[0]["treatment_id"].startswith("tr_blast_")
    pest = make(disease="dead_heart", variety="Jyothi", days_to_harvest=None)
    assert valid(pest) and sprays(pest)[0]["treatment_id"].startswith("tr_dead_heart_")
    assert sprays(pest)[0]["pop_ref"] == "KAU-POP p.31"  # Table 10, the insecticide guide


def test_the_new_key_is_declared_in_english_only():
    entry = KEYS[CHECK_HARVEST]
    assert entry["en"] and entry["ml"] == "" and entry["params"] == {}


# ---- contract v1.1: harvest and excluded --------------------------------------
@pytest.mark.parametrize(("over", "harvest"), [
    ({"days_to_harvest": 70}, ("2027-02-28", 70, "farmer", None)),
    ({"variety": "Uma"}, ("2027-02-28", 70, "variety_duration", "KAU-POP p.9")),  # 115 - 45
    ({"variety": "Uma", "sowing_date": TODAY - timedelta(days=130)},
     ("2026-12-20", 0, "variety_duration", "KAU-POP p.9")),  # past its duration: 0 days left
    ({}, (None, None, "unknown", None)),
], ids=["farmer", "variety", "overdue", "unknown"])
def test_harvest_says_where_the_date_came_from(over, harvest):
    plan = make(disease="blast", **{"days_to_harvest": None, **over}).plan
    assert plan["harvest"] == dict(zip(("date", "days_to_harvest", "source", "pop_ref"), harvest, strict=True))
    assert plan["field"]["days_to_harvest"] == plan["harvest"]["days_to_harvest"]


@pytest.mark.parametrize("disease", SICK)
def test_unknown_harvest_always_has_the_check_step(disease):  # also without a spray: plan.schema.json, harvest
    assert keys(make(disease=disease, days_to_harvest=None))[0] == CHECK_HARVEST


@pytest.mark.parametrize(("fixture", "over", "key", "params"), [
    (row(QUINALPHOS), {"days_to_harvest": 5}, "phi_too_long", {"phi_days": 7, "days_to_harvest": 5}),
    (row("tr_blast_01", stage_min="46"), {}, "not_at_this_stage", {}),
    (row("tr_dead_heart_14"), {}, "water_volume_missing", {}),
    (row("tr_blast_01"), {"preference": "organic"}, "not_organic", {}),
], ids=["phi", "stage", "volume", "organic"])
def test_excluded_in_the_plan(fixture, over, key, params):
    result = make([fixture], **over)
    assert valid(result) and result.plan["excluded"] == [{
        "treatment_id": fixture["id"], "product": fixture["product"],
        "reason": {"key": f"plan.excluded.{key}", "params": params}, "pop_ref": fixture["pop_ref"]}]


def test_reasons_without_a_contract_key_stay_out_of_the_plan():
    result = make(disease="blast")  # no_dose, mixed_family, no_soil_text, not_chosen
    assert result.excluded and result.plan["excluded"] == []
    biological = make([row(AZADIRACHTIN)], preference="chemical")
    assert biological.excluded and biological.plan["excluded"] == []


def test_phi_days_is_not_on_a_step_yet():
    """OPEN, for A: delete this test when plan.schema.json allows phi_days on a spray step."""
    [step] = sprays(make([row(QUINALPHOS)]))
    assert "phi_days" not in step and step["phi_warning"]["params"]["phi_days"] == 7


# ---- water by crop age: KAU-POP p.32 note 4, the ranges are our reading (GAPS G64) -----
def sown(das):
    return {"sowing_date": None if das is None else TODAY - timedelta(days=das)}


@pytest.mark.parametrize(("das", "water"), [  # 2 ha: 200 x 2, 300 x 2, 500 x 2
    (None, None), (29, None), (30, 400), (44, 400), (45, 600), (59, 600), (60, 1000), (120, 1000),
])
@pytest.mark.parametrize(("treatment", "text", "no_water"), [
    ("tr_dead_heart_06", "plan.step.spray_high_volume", "plan.step.spray_no_water"),
    ("tr_tungro_01", "plan.step.spray_vector", "plan.step.spray_vector_no_water"),
])
def test_water_follows_the_crop_age(treatment, text, no_water, das, water):
    result = make([row(treatment)], **sown(das))
    [step] = sprays(result)
    assert (step["quantity"], step["water_l"]) == (2000, water) and valid(result)
    assert step["text"]["key"] == (text if water else no_water)
    assert ("water_note" in step) == (water is None)
    assert result.plan["excluded"] == []  # the quantity is known, so the product stays


def test_only_insecticide_sprays_get_water_by_age():
    for treatment in ("tr_blast_01", "tr_brown_spot_01", AZADIRACHTIN):  # two fungicides, one biological
        assert sprays(make([row(treatment)], **sown(45)))[0]["water_l"] is None
    assert reasons(make([row("tr_dead_heart_14")], **sown(45))) == {"tr_dead_heart_14": "volume_missing"}


def test_per_litre_insecticide_rounds_the_water_first():
    fixture = row("tr_dead_heart_06", rate_per_ha="", rate_per_l="2")  # FIXTURE: 2 ml per litre
    [step] = sprays(make([fixture], area_ha=Decimal("0.375"), **sown(45)))
    assert (step["water_l"], step["quantity"]) == (110, 220)  # 300 x 0.375 = 112.5 -> 110; 2 x 110
    assert reasons(make([fixture], **sown(29))) == {"tr_dead_heart_06": "volume_missing"}


def test_a_second_spray_uses_the_age_on_its_own_day():
    fixture = row("tr_dead_heart_06", repeat_days="10")  # FIXTURE: day 40 and day 50
    assert [s["water_l"] for s in sprays(make([fixture], **sown(40)))] == [400, 600]


def test_the_water_table_says_the_ranges_are_our_reading():
    table = load_rows("water_by_crop_age")
    assert len(table) == 3
    for r in table:
        assert r["pop_ref"] == "KAU-POP p.32"
        assert "High volume equipment" in r["note"] and "our reading" in r["note"]


# ---- dates --------------------------------------------------------------------
@pytest.mark.parametrize(("today", "check"), [
    (date(2026, 11, 27), "2026-12-04"), (date(2026, 12, 28), "2027-01-04"), (date(2028, 2, 25), "2028-03-03"),
], ids=["month", "year", "leap"])
def test_dates_cross_a_month_and_a_year(today, check):
    result = make([row("tr_blast_01")], today=today, sowing_date=today - timedelta(days=45))
    assert result.step_dates == [today.isoformat(), check]
    assert result.plan["next_check_date"] == check
    assert result.plan["steps"][-1]["text"]["params"]["recheck_date"] == check


# ---- second application at a crop stage: TEST-ONLY rows, not POP data ---------
@pytest.mark.parametrize(("das", "harvest", "days"), [
    (45, None, [0, 11]),  # reproductive starts on DAS 56 with the PLACEHOLDER cut-offs
    (45, 18, [0, 11]), (45, 17, [0]),  # 11 + PHI 7 = 18
    (56, None, [0]), (60, None, [0]),  # the stage has already started
])
def test_only_row_second_spray_at_a_stage(das, harvest, days):
    test_only = row(QUINALPHOS, repeat_stage="reproductive")
    today = date(2026, 12, 28)
    result = make([test_only], today=today, sowing_date=today - timedelta(days=das), days_to_harvest=harvest)
    assert [s["day_offset"] for s in sprays(result)] == days and valid(result)
    offsets = [s["day_offset"] for s in result.plan["steps"]]
    assert offsets == sorted(offsets)
    assert result.step_dates == [(today + timedelta(days=d)).isoformat() for d in offsets]


def test_no_real_row_has_a_repeat():
    assert not any(t.get("repeat_stage") or t["repeat_days"] for t in TREATMENTS)
