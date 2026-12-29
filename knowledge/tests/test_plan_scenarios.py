"""B7: 10 realistic plans, each expected value worked out by hand from KAU-POP 2016.

    python -m pytest knowledge/tests/test_plan_scenarios.py      (needs jsonschema; no database)

DRAFT, not expert-reviewed.  The same scenarios as a readable table: docs/review/plan_scenarios.md.

Rules of this file:
* Pages are PRINTED pages of sources/pop2016.pdf (PDF page = printed page + 8).
* Expected numbers are typed in by hand.  Nothing here calls the generator's helpers (round_friendly,
  dose, load_rows, ...) and nothing is copied from its output.
* Rounding (docs/design/plan_generator.md section 3): 2 significant figures, half up.  For a per-litre
  dose the WATER is rounded first and the quantity is computed from the rounded water.
* If a scenario fails: check the POP page first.  Do not change the expected value to make it pass.

Every plan is validated as the generator writes it, against docs/contracts/plan.schema.json exactly as it is in
the repo: no patch and no converter.
"""

import csv
import json
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from knowledge.plan.generator import NoPlanForNormal, generate_plan

# ---- the scenarios (inputs) ---------------------------------------------------
UNLISTED = "Not in Table 3"  # stands for any variety that KAU-POP Table 3 (p.5-12) does not list
COLUMNS = ("disease", "area", "sown", "today", "age", "variety", "harvest", "preference", "special")
# age = days after sowing, counted by hand (see EXPECTED).  harvest = the farmer's answer in days, None = not known.
# fmt: off
SCENARIOS = {
    # id   disease                  area ha  sown                today               age  variety   harvest preference  special condition
    "1":  ("blast",                 "1",     date(2026, 10, 31), date(2026, 12, 10), 40,  "Uma",    None,   "organic",  "per-litre dose, vegetative"),
    "2":  ("blast",                 "0.25",  date(2026, 11, 19), date(2026, 12, 29), 40,  "Uma",    None,   "organic",  "as 1, small field; crosses 31 December"),
    "3":  ("brown_spot",            "0.625", date(2026, 12, 14), date(2027, 1, 28),  45,  None,     60,     "any",      "per-hectare dose; crosses a month end"),
    "4a": ("bacterial_leaf_blight", "1.5",   date(2026, 11, 5),  date(2026, 12, 15), 40,  None,     60,     "organic",  "same field as 4b"),
    "4b": ("bacterial_leaf_blight", "1.5",   date(2026, 11, 5),  date(2026, 12, 15), 40,  None,     60,     "chemical", "no chemical row in the CSV"),
    "5a": ("dead_heart",            "0.8",   date(2026, 8, 22),  date(2026, 12, 10), 110, "Uma",    None,   "chemical", "5 days to harvest, whole CSV"),
    "5b": ("dead_heart",            "0.8",   date(2026, 8, 22),  date(2026, 12, 10), 110, "Uma",    None,   "chemical", "as 5a, CONSTRUCTED ROW SET: only rows 06 and 07"),
    "6":  ("hispa",                 "1",     date(2026, 11, 5),  date(2026, 12, 15), 40,  None,     60,     "any",      "no treatment rows: preventive only"),
    "7":  ("tungro",                "0.75",  date(2026, 11, 5),  date(2026, 12, 15), 40,  None,     60,     "any",      "the spray is against the leafhopper"),
    "8":  ("downy_mildew",          "1",     date(2026, 11, 5),  date(2026, 12, 15), 40,  None,     60,     "any",      "no treatment and no preventive rows"),
    "9":  ("normal",                "1",     date(2026, 11, 5),  date(2026, 12, 15), 40,  None,     60,     "any",      "healthy crop: no plan"),
    "10": ("blast",                 "1.5",   date(2026, 11, 5),  date(2026, 12, 15), 40,  UNLISTED, None,   "chemical", "duration unknown: check the harvest date"),
}
# fmt: on

# 5b is a CONSTRUCTED ROW SET: two real rows, unchanged, without the other 14.  It shows the PHI rule choosing
# the shorter-PHI product, which the whole CSV cannot show (there a product without a printed PHI wins, see 5a).
ONLY_ROWS = {"5b": {"tr_dead_heart_06", "tr_dead_heart_07"}}

CHECK_HARVEST, CONTACT_KVK = "plan.step.check_harvest_date", "plan.step.contact_kvk"
SPRAY, SPRAY_NO_WATER = "plan.step.spray", "plan.step.spray_no_water"
SPRAY_HIGH_VOLUME = "plan.step.spray_high_volume"  # dead heart, water by crop age
SPRAY_VECTOR, RECHECK = "plan.step.spray_vector", "plan.recheck.notice"
DRAFT, SAFETY = "disclaimer.draft_pop_2016", "disclaimer.chemical_safety"

# Insecticide water (5a, 5b, 7): p.32 note 4, 200, 300 and 500 l/ha at 30, 45 and 60 days after sowing, high volume
# equipment.  POP prints only these points; the ranges 30-44, 45-59 and 60 or older are our reading (GAPS G64).
# "Why empty" for water_l None (3, 10): no volume is entered for the fungicide rows (p.34 note 7 is general, GAPS B10).
BLAST_1_AND_2_OUT = {
    # chemical products, the farmer wants organic
    "tr_blast_01": "preference", "tr_blast_05": "preference", "tr_blast_06": "preference",
    "tr_blast_07": "preference", "tr_blast_09": "preference",
    "tr_blast_02": "no_dose", "tr_blast_08": "no_dose",  # p.35 and p.364 print different doses (GAPS G9)
    "tr_blast_04": "no_soil_text",  # soil application; the step texts only say "spray"
}
BLAST_PREVENTIVE = ["plan.prev.blast.solarised_nursery", "plan.prev.blast.seed_treatment"]  # p.15, p.14
DEAD_HEART_PREVENTIVE = [  # p.26, p.26, p.28, p.27
    "plan.prev.dead_heart.collect_egg_masses", "plan.prev.dead_heart.tolerant_variety",
    "plan.prev.dead_heart.pheromone_traps", "plan.prev.dead_heart.check_threshold",
]

EXPECTED = {
    # 1. Pseudomonas fluorescens, foliar spray 10 g per litre: p.36 (D. Biocontrol).
    #    Water 500 litres for high volume spraying: p.34 note 7; "in 500 l water/ha": p.358.
    #    Water    500 l/ha x 1 ha  = 500 l
    #    Quantity 10 g/l x 500 l   = 5000 g
    #    PHI: POP prints none.
    #    Age      31 Oct -> 30 Nov = 30 days, -> 10 Dec = 10 more: 40
    #    Harvest  Uma 115-120 days, p.9: lowest 115 - 40 = 75 days
    #    Re-check 10 Dec + 7 = 17 Dec
    "1": {
        "spray": {"treatment_id": "tr_blast_03", "product": "Pseudomonas fluorescens", "quantity": 5000,
                  "unit": "unit.g", "water_l": 500, "phi_days": None, "pop_ref": "KAU-POP p.36"},
        "excluded": BLAST_1_AND_2_OUT, "harvest": (75, "variety"),
        "steps": [("2026-12-10", SPRAY), ("2026-12-17", RECHECK)],
        "preventive": BLAST_PREVENTIVE, "disclaimer": [DRAFT],
    },
    # 2. Same pages as 1.
    #    Water    500 l/ha x 0.25 ha = 125 l -> 2 figures, half up (12|5) = 130 l
    #    Quantity 10 g/l x 130 l     = 1300 g   (from the rounded water, so the mix stays 10 g per litre)
    #    Age      19 Nov -> 19 Dec = 30 days, -> 29 Dec = 10 more: 40.   Harvest 115 - 40 = 75 days
    #    Re-check 29 Dec + 7: 29 + 7 = 36, 36 - 31 = 5 Jan 2027
    "2": {
        "spray": {"treatment_id": "tr_blast_03", "product": "Pseudomonas fluorescens", "quantity": 1300,
                  "unit": "unit.g", "water_l": 130, "phi_days": None, "pop_ref": "KAU-POP p.36"},
        "excluded": BLAST_1_AND_2_OUT, "harvest": (75, "variety"),
        "steps": [("2026-12-29", SPRAY), ("2027-01-05", RECHECK)],
        "preventive": BLAST_PREVENTIVE, "disclaimer": [DRAFT],
    },
    # 3. Mancozeb 75 WP, 2 kg per ha: p.35, Table 11 A1.  PHI: POP prints none.
    #    Quantity 2 kg/ha x 0.625 ha = 1.25 kg -> 2 figures, half up (1.2|5) = 1.3 kg
    #    Age      14 Dec -> 31 Dec = 17 days, -> 28 Jan = 28 more: 45
    #    Re-check 28 Jan + 7: 28 + 7 = 35, 35 - 31 = 4 Feb
    "3": {
        "spray": {"treatment_id": "tr_brown_spot_01", "product": "Mancozeb 75 WP", "quantity": 1.3,
                  "unit": "unit.kg", "water_l": None, "phi_days": None, "pop_ref": "KAU-POP p.35"},
        "excluded": {
            "tr_brown_spot_02": "not_chosen", "tr_brown_spot_03": "not_chosen", "tr_brown_spot_05": "not_chosen",
            "tr_brown_spot_04": "no_dose",  # p.35 and p.364 print different doses (GAPS G9)
            "tr_brown_spot_06": "mixed_family",  # biocontrol is not used along with chemicals: p.334
            "tr_brown_spot_07": "no_soil_text",
        },
        "harvest": (60, "farmer"),
        "steps": [("2027-01-28", SPRAY_NO_WATER), ("2027-02-04", RECHECK)],
        "preventive": ["plan.prev.brown_spot.seed_treatment"], "disclaimer": [DRAFT, SAFETY],  # p.36
    },
    # 4a. Pseudomonas fluorescens 10 g per litre: p.36.  Water 500 l: p.34 note 7, p.358.  PHI: POP prints none.
    #    Water    500 l/ha x 1.5 ha = 750 l
    #    Quantity 10 g/l x 750 l    = 7500 g
    #    Age      5 Nov -> 30 Nov = 25 days, -> 15 Dec = 15 more: 40   (the same dates in 4b, 6, 7, 8, 10)
    #    Re-check 15 Dec + 7 = 22 Dec
    "4a": {
        "spray": {"treatment_id": "tr_bacterial_leaf_blight_02", "product": "Pseudomonas fluorescens",
                  "quantity": 7500, "unit": "unit.g", "water_l": 750, "phi_days": None, "pop_ref": "KAU-POP p.36"},
        "excluded": {
            "tr_bacterial_leaf_blight_01": "preference",  # cowdung extract, p.34: `organic` is empty = unknown
            "tr_bacterial_leaf_blight_03": "no_soil_text",
        },
        "harvest": (60, "farmer"),
        "steps": [("2026-12-15", SPRAY), ("2026-12-22", RECHECK)],
        "preventive": ["plan.prev.bacterial_leaf_blight.bleaching_powder",  # p.34 note 2
                       "plan.prev.bacterial_leaf_blight.seed_treatment"],  # p.36
        "disclaimer": [DRAFT],
    },
    # 4b. No chemical row: Streptocycline is in POP p.35, but its dose unit is unclear (GAPS B13, G12), so it was
    #    never entered for this disease.  All three rows are biological, so there is no spray and no quantity.
    "4b": {
        "spray": None,
        "excluded": {"tr_bacterial_leaf_blight_01": "preference", "tr_bacterial_leaf_blight_02": "preference",
                     "tr_bacterial_leaf_blight_03": "preference"},
        "harvest": (60, "farmer"),
        "steps": [("2026-12-15", CONTACT_KVK), ("2026-12-22", RECHECK)],
        "preventive": ["plan.prev.bacterial_leaf_blight.bleaching_powder",
                       "plan.prev.bacterial_leaf_blight.seed_treatment"],
        "disclaimer": [DRAFT],
    },
    # 5a. Whole CSV.  Cartap hydrochloride 50 SP, 1 kg per ha: p.31, Table 10 row 4.
    #    Quantity 1 kg/ha x 0.8 ha = 0.8 kg
    #    Water    day 110: 500 l/ha x 0.8 ha = 400 l   (p.32 note 4)
    #    Age      22 Aug -> 31 Aug = 9, Sep 30, Oct 31, Nov 30, -> 10 Dec = 10: 9 + 30 + 31 + 30 + 10 = 110
    #    Harvest  Uma 115, p.9: 115 - 110 = 5 days
    #    PHI      p.32 note 6: quinalphos 7, malathion 3 days.  7 > 5: out.  3 <= 5: may stay.
    #    Re-check 10 Dec + 7 = 17 Dec
    #    GAP (GAPS B7): POP prints no PHI for Cartap, so it is sprayed 5 days before harvest WITHOUT a warning.
    #    "No PHI printed" does not mean "safe".  Ask an expert.
    "5a": {
        "spray": {"treatment_id": "tr_dead_heart_02", "product": "Cartap hydrochloride 50 SP", "quantity": 0.8,
                  "unit": "unit.kg", "water_l": 400, "phi_days": None, "pop_ref": "KAU-POP p.31"},
        "excluded": {
            "tr_dead_heart_07": ("phi", 7, 5),  # Quinalphos: phi_days 7 > 5 days to harvest
            "tr_dead_heart_01": "stage", "tr_dead_heart_11": "stage",  # granules only up to booting: p.32 note 2
            "tr_dead_heart_03": "not_chosen", "tr_dead_heart_04": "not_chosen", "tr_dead_heart_05": "not_chosen",
            "tr_dead_heart_06": "not_chosen",  # Malathion passes the PHI rule, but row 02 comes first
            "tr_dead_heart_08": "not_chosen", "tr_dead_heart_09": "not_chosen", "tr_dead_heart_10": "not_chosen",
            "tr_dead_heart_12": "no_dose", "tr_dead_heart_13": "no_dose",  # GAPS G22, G23
            "tr_dead_heart_14": "preference", "tr_dead_heart_15": "preference", "tr_dead_heart_16": "preference",
        },
        "harvest": (5, "variety"),
        "steps": [("2026-12-10", SPRAY_HIGH_VOLUME), ("2026-12-17", RECHECK)],
        "preventive": DEAD_HEART_PREVENTIVE, "disclaimer": [DRAFT, SAFETY],
    },
    # 5b. CONSTRUCTED ROW SET (rows 06 and 07 only).  Malathion 50 EC/AF, 1000 ml per ha: p.31, Table 10 row 12.
    #    Quantity 1000 ml/ha x 0.8 ha = 800 ml.  Water 500 l/ha x 0.8 ha = 400 l.  Dates, harvest and PHI as in 5a.
    "5b": {
        "spray": {"treatment_id": "tr_dead_heart_06", "product": "Malathion 50 EC/AF", "quantity": 800,
                  "unit": "unit.ml", "water_l": 400, "phi_days": 3, "pop_ref": "KAU-POP p.31-32"},
        "excluded": {"tr_dead_heart_07": ("phi", 7, 5)},
        "harvest": (5, "variety"),
        "steps": [("2026-12-10", SPRAY_HIGH_VOLUME), ("2026-12-17", RECHECK)],
        "preventive": DEAD_HEART_PREVENTIVE, "disclaimer": [DRAFT, SAFETY],
    },
    # 6. PREVENTIVE ONLY: treatments.csv has no hispa row (p.30 describes the symptoms and gives no management).
    #    Threshold 2 adults or 2 damaged leaves per hill: p.27, Table 8.
    "6": {
        "spray": None, "excluded": {}, "harvest": (60, "farmer"),
        "steps": [("2026-12-15", CONTACT_KVK), ("2026-12-22", RECHECK)],
        "preventive": ["plan.prev.hispa.check_threshold"], "disclaimer": [DRAFT],
    },
    # 7. Quinalphos 25 EC/AF, 1000 ml per ha: p.31, Table 10 row 14 ("rice jassids"); named against leaf hoppers
    #    "if needed": p.30.  Against the insect, not the virus (GAPS G30).
    #    Quantity 1000 ml/ha x 0.75 ha = 750 ml
    #    Water    day 40: 200 l/ha x 0.75 ha = 150 l   (p.32 note 4)
    #    PHI      7 days, p.32 note 6.  7 <= 60: it stays, with the warning
    "7": {
        "spray": {"treatment_id": "tr_tungro_01", "product": "Quinalphos 25 EC/AF", "quantity": 750,
                  "unit": "unit.ml", "water_l": 150, "phi_days": 7, "pop_ref": "KAU-POP p.31-32"},
        "excluded": {"tr_tungro_02": "no_dose"},  # Imidacloprid: the p.31 dose is for brown plant hopper only
        "harvest": (60, "farmer"),
        "steps": [("2026-12-15", SPRAY_VECTOR), ("2026-12-22", RECHECK)],
        "preventive": ["plan.prev.tungro.resistant_variety", "plan.prev.tungro.check_threshold"],  # p.8, p.27
        "disclaimer": [DRAFT, SAFETY],
    },
    # 8. GAP (GAPS B2, G20): downy mildew is not in the POP rice chapter, so there is no treatment row AND no
    #    preventive row.  The preventive list is empty; nothing is invented to fill it.
    "8": {
        "spray": None, "excluded": {}, "harvest": (60, "farmer"),
        "steps": [("2026-12-15", CONTACT_KVK), ("2026-12-22", RECHECK)],
        "preventive": [], "disclaimer": [DRAFT],
    },
    # 9. normal: no plan, see test_normal_has_no_plan.
    # 10. Isoprothiolane 40 EC, 750 ml per ha: p.35, Table 11 B7.  PHI: POP prints none.
    #    Quantity 750 ml/ha x 1.5 ha = 1125 ml -> 2 figures, half up (11|25) = 1100 ml
    #    Harvest  the variety is not in Table 3 (p.5-12) and the farmer does not know: unknown, so a warning step
    "10": {
        "spray": {"treatment_id": "tr_blast_01", "product": "Isoprothiolane 40 EC", "quantity": 1100,
                  "unit": "unit.ml", "water_l": None, "phi_days": None, "pop_ref": "KAU-POP p.35"},
        "excluded": {
            "tr_blast_02": "no_dose", "tr_blast_08": "no_dose",  # GAPS G9
            "tr_blast_03": "preference", "tr_blast_04": "preference",  # biological
            "tr_blast_05": "not_chosen", "tr_blast_06": "not_chosen",
            "tr_blast_07": "not_chosen", "tr_blast_09": "not_chosen",
        },
        "harvest": (None, "unknown"),
        "steps": [("2026-12-15", CHECK_HARVEST), ("2026-12-15", SPRAY_NO_WATER), ("2026-12-22", RECHECK)],
        "preventive": BLAST_PREVENTIVE, "disclaimer": [DRAFT, SAFETY],
    },
}

# Contract v1.1, by hand.  harvest = (date, days, source, page).  The rows are those in plan["excluded"].
FARMER_60 = ("2027-02-13", 60, "farmer", None)  # 15 Dec + 60: 16 to 31 Dec, 31 Jan, 13 more
NOT_ORGANIC = {f"tr_blast_{n}": "plan.excluded.not_organic" for n in ("01", "05", "06", "07", "09")}
PHI_7 = {"tr_dead_heart_07": "plan.excluded.phi_too_long"}  # p.32 note 6
UMA_5 = ("2026-12-15", 5, "variety_duration", "KAU-POP p.9")  # 10 Dec + 5
V1_1 = {
    # 10 Dec + 75: 21 to 31 Dec, 31 Jan, 23 more
    "1": (("2027-02-23", 75, "variety_duration", "KAU-POP p.9"), NOT_ORGANIC),
    # 29 Dec + 75: 2 to 31 Dec, 31 Jan, 28 Feb, 14 more
    "2": (("2027-03-14", 75, "variety_duration", "KAU-POP p.9"), NOT_ORGANIC),
    "3": (("2027-03-29", 60, "farmer", None), {}),  # 28 Jan + 60: 3 to 31 Jan, 28 Feb, 29 more
    "4a": (FARMER_60, {"tr_bacterial_leaf_blight_01": "plan.excluded.not_organic"}),
    "4b": (FARMER_60, {}),  # out because they are biological: the contract has no key for that
    "5a": (UMA_5, {**PHI_7, "tr_dead_heart_01": "plan.excluded.not_at_this_stage",  # p.32 note 2
                   "tr_dead_heart_11": "plan.excluded.not_at_this_stage"}),
    "5b": (UMA_5, PHI_7),
    "6": (FARMER_60, {}), "7": (FARMER_60, {}), "8": (FARMER_60, {}),
    "10": ((None, None, "unknown", None), {}),
}


# ---- running a scenario -------------------------------------------------------
def read_csv(name):
    with (ROOT / "knowledge" / f"{name}.csv").open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


TREATMENTS, PREVENTIVE, DISEASES = (read_csv(n) for n in ("treatments", "preventive_measures", "diseases"))


def run(sid):
    s = dict(zip(COLUMNS, SCENARIOS[sid], strict=True))
    keep = ONLY_ROWS.get(sid)
    return generate_plan(
        case_id=f"B7-{sid}", disease_id=s["disease"], area_ha=Decimal(s["area"]), sowing_date=s["sown"],
        today=s["today"], days_to_harvest=s["harvest"], preference=s["preference"], variety=s["variety"],
        treatments=[t for t in TREATMENTS if keep is None or t["id"] in keep],
        preventive=PREVENTIVE, diseases=DISEASES,
    )


SCHEMA = json.loads((ROOT / "docs" / "contracts" / "plan.schema.json").read_text(encoding="utf-8"))
VALIDATOR = Draft202012Validator(SCHEMA, format_checker=Draft202012Validator.FORMAT_CHECKER)


# ---- the tests ----------------------------------------------------------------
def test_every_scenario_has_an_expected_result():
    assert set(SCENARIOS) == set(EXPECTED) | {"9"}
    assert len({sid.rstrip("ab") for sid in SCENARIOS}) == 10


@pytest.mark.parametrize("sid", EXPECTED)
def test_treatment_and_quantity(sid):
    want = EXPECTED[sid]["spray"]
    sprays = [s for s in run(sid).plan["steps"] if s["action"] == "spray"]
    if want is None:
        assert sprays == []
        return
    [step] = sprays
    got = {k: step[k] for k in want if k != "phi_days"}
    got["phi_days"] = step["phi_warning"] and step["phi_warning"]["params"]["phi_days"]
    assert got == want

    # The sentence the farmer reads has the same numbers.
    params = {"day": 0, "product": want["product"], "qty": want["quantity"], "unit": want["unit"]}
    if want["water_l"] is not None:
        params["water_l"] = want["water_l"]
    assert step["text"]["params"] == params
    if want["phi_days"] is not None:
        assert step["phi_warning"] == {
            "key": "plan.phi.warning", "params": {"phi_days": want["phi_days"], "product": want["product"]}}


@pytest.mark.parametrize("sid", EXPECTED)
def test_excluded_treatments(sid):
    got = {
        e.treatment_id: e.reason if e.phi_days is None else (e.reason, e.phi_days, e.days_to_harvest)
        for e in run(sid).excluded
    }
    assert got == EXPECTED[sid]["excluded"]


@pytest.mark.parametrize("sid", EXPECTED)
def test_steps_and_dates(sid):
    want, result = EXPECTED[sid], run(sid)
    plan = result.plan
    assert [(d, s["text"]["key"]) for d, s in zip(result.step_dates, plan["steps"], strict=True)] == want["steps"]
    assert [s["day_offset"] for s in plan["steps"]] == [0] * (len(want["steps"]) - 1) + [7]
    recheck = want["steps"][-1][0]
    assert plan["next_check_date"] == recheck
    assert plan["steps"][-1]["text"]["params"] == {"recheck_date": recheck, "day": 7}
    assert plan["field"]["stage_das"] == SCENARIOS[sid][COLUMNS.index("age")]
    assert (plan["field"]["days_to_harvest"], result.harvest_source) == want["harvest"]


@pytest.mark.parametrize("sid", EXPECTED)
def test_preventive_and_disclaimer(sid):
    plan = run(sid).plan
    assert [m["key"] for m in plan["preventive"]] == EXPECTED[sid]["preventive"]
    assert [m["key"] for m in plan["disclaimer"]] == EXPECTED[sid]["disclaimer"]


@pytest.mark.parametrize("sid", EXPECTED)
def test_plan_is_valid_v1_1(sid):
    plan = run(sid).plan
    assert plan["plan_schema_version"] == "1.1"
    assert [e.message for e in VALIDATOR.iter_errors(plan)] == []
    assert [(s["date"], s["text"]["key"]) for s in plan["steps"]] == EXPECTED[sid]["steps"]

    harvest, excluded = V1_1[sid]
    assert tuple(plan["harvest"][k] for k in ("date", "days_to_harvest", "source", "pop_ref")) == harvest
    assert {e["treatment_id"]: e["reason"]["key"] for e in plan["excluded"]} == excluded
    for e in plan["excluded"]:
        phi = e["reason"]["key"] == "plan.excluded.phi_too_long"
        assert e["reason"]["params"] == ({"phi_days": 7, "days_to_harvest": 5} if phi else {})


def test_normal_has_no_plan():
    with pytest.raises(NoPlanForNormal):
        run("9")
