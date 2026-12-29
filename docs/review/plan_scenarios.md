# Plan generator: 10 scenarios checked by hand (B7)

> **Draft, not expert-reviewed.**
> **Numbers from KAU-POP 2016, checked by hand by the author.**

Tests: `knowledge/tests/test_plan_scenarios.py`. Owner: B. All pages are **printed** pages of `sources/pop2016.pdf` (PDF page = printed page + 8).

**The generator writes contract v1.1 itself.** The tests validate each plan, as written, against the unchanged `docs/contracts/plan.schema.json`. A's converter is not used.

**Open item for A:** the schema has no `phi_days` field on spray steps, so the plan does not have one. The number is only in `phi_warning`.

Rounding: 2 significant figures, half up. For a per-litre dose the water is rounded first (`docs/design/plan_generator.md`, section 3).

## Inputs

| # | Disease | Area (ha) | Crop age (days) | Variety | Farmer's days to harvest | Preference | Special condition |
|---|---|---|---|---|---|---|---|
| 1 | blast | 1 | 40, vegetative | Uma | not known | organic | per-litre dose |
| 2 | blast | 0.25 | 40, vegetative | Uma | not known | organic | small field; crosses 31 December |
| 3 | brown_spot | 0.625 | 45 | not given | 60 | any | per-hectare dose; crosses a month end |
| 4a | bacterial_leaf_blight | 1.5 | 40 | not given | 60 | organic | same field as 4b |
| 4b | bacterial_leaf_blight | 1.5 | 40 | not given | 60 | chemical | no chemical row in the CSV |
| 5a | dead_heart | 0.8 | 110 | Uma | not known | chemical | 5 days to harvest, whole CSV |
| 5b | dead_heart | 0.8 | 110 | Uma | not known | chemical | as 5a, **constructed row set**: only rows 06 and 07 |
| 6 | hispa | 1 | 40 | not given | 60 | any | no treatment rows |
| 7 | tungro | 0.75 | 40 | not given | 60 | any | spray against the leafhopper |
| 8 | downy_mildew | 1 | 40 | not given | 60 | any | not in the POP rice chapter |
| 9 | normal | 1 | 40 | not given | 60 | any | healthy crop |
| 10 | blast | 1.5 | 40 | not in Table 3 | not known | chemical | variety duration unknown |

Scenarios 1 and 2 need the preference "organic": the only per-litre blast row that can be used is a biocontrol product, and with "any" the generator picks the first row, a per-hectare chemical.

## Expected treatment and quantity

| # | Treatment row | Hand calculation | Quantity | Water | PHI |
|---|---|---|---|---|---|
| 1 | `tr_blast_03` Pseudomonas fluorescens | 500 l/ha × 1 = 500 l; 10 g/l × 500 l | **5000 g** (p.36) | **500 l** (p.34 note 7, p.358) | none in POP |
| 2 | `tr_blast_03` Pseudomonas fluorescens | 500 × 0.25 = 125 → 130 l; 10 × 130 | **1300 g** (p.36) | **130 l** (p.34 note 7, p.358) | none in POP |
| 3 | `tr_brown_spot_01` Mancozeb 75 WP | 2 kg/ha × 0.625 = 1.25 | **1.3 kg** (p.35) | not in the CSV | none in POP |
| 4a | `tr_bacterial_leaf_blight_02` Pseudomonas fluorescens | 500 × 1.5 = 750 l; 10 × 750 | **7500 g** (p.36) | **750 l** (p.34 note 7, p.358) | none in POP |
| 4b | none: contact KVK | - | - | - | - |
| 5a | `tr_dead_heart_02` Cartap hydrochloride 50 SP | 1 kg/ha × 0.8; water, day 110: 500 l/ha × 0.8 = 400 l | **0.8 kg** (p.31) | **400 l** (p.32 note 4) | **none in POP, see Gaps** |
| 5b | `tr_dead_heart_06` Malathion 50 EC/AF | 1000 ml/ha × 0.8; water, day 110: 500 l/ha × 0.8 = 400 l | **800 ml** (p.31) | **400 l** (p.32 note 4) | 3 days (p.32 note 6) |
| 6 | none: preventive step + contact KVK | - | - | - | - |
| 7 | `tr_tungro_01` Quinalphos 25 EC/AF | 1000 ml/ha × 0.75; water, day 40: 200 l/ha × 0.75 = 150 l | **750 ml** (p.31) | **150 l** (p.32 note 4) | 7 days (p.32 note 6) |
| 8 | none: contact KVK | - | - | - | - |
| 9 | no plan (`NoPlanForNormal`) | - | - | - | - |
| 10 | `tr_blast_01` Isoprothiolane 40 EC | 750 ml/ha × 1.5 = 1125 | **1100 ml** (p.35) | not in the CSV | none in POP |

**Water by crop age (5a, 5b, 7).** KAU-POP p.32 note 4 prints 200, 300 and 500 l/ha at 30, 45 and 60 days after sowing, for **high volume equipment**. It prints only these three points. The ranges are **our reading** and an expert must confirm them (GAPS G64):

| Days after sowing | Water (l/ha) |
|---|---|
| below 30, or not known | none |
| 30 to 44 | 200 |
| 45 to 59 | 300 |
| 60 and older | 500 |

They are in `knowledge/water_by_crop_age.csv` and are used only for the chemical sprays against dead_heart and tungro. The farmer text says that the water is for high volume equipment. Low volume equipment (p.32 note 5) is not covered.

## Excluded treatments

Row numbers are the last part of the id, for example 07 = `tr_dead_heart_07`.

| # | Excluded rows and reason |
|---|---|
| 1, 2 | 01, 05, 06, 07, 09: chemical, the farmer wants organic. 02, 08: no dose entered (p.35 and p.364 differ, GAPS G9). 04: soil application, no step text for it |
| 3 | 02, 03, 05: usable, but not chosen (first row by id wins). 04: no dose entered (GAPS G9). 06: biocontrol is not mixed with chemicals (p.334). 07: soil application |
| 4a | 01 cowdung extract: not marked organic in the CSV (empty = unknown). 03: soil application |
| 4b | 01, 02, 03: all biological, the farmer wants chemical |
| 5a | **07 Quinalphos: PHI 7 days > 5 days to harvest (p.32 note 6).** 01, 11: granules only up to booting (p.32 note 2). 03, 04, 05, 06, 08, 09, 10: usable, but not chosen. 12, 13: no dose entered (GAPS G22, G23). 14, 15, 16: biological, the farmer wants chemical |
| 5b | **07 Quinalphos: PHI 7 days > 5 days to harvest (p.32 note 6)** |
| 6, 8 | nothing to exclude: no treatment rows |
| 7 | 02 Imidacloprid: no dose entered (p.31 gives one for brown plant hopper only, GAPS G31) |
| 10 | 02, 08: no dose entered (GAPS G9). 03, 04: biological, the farmer wants chemical. 05, 06, 07, 09: usable, but not chosen |

In the plan itself, `excluded[]` lists only the reasons that contract v1.1 has a key for:

| # | In `excluded[]` |
|---|---|
| 1, 2 | 01, 05, 06, 07, 09: `not_organic` |
| 4a | 01: `not_organic` |
| 5a | 07: `phi_too_long` (7 days, 5 to harvest). 01, 11: `not_at_this_stage` |
| 5b | 07: `phi_too_long` (7 days, 5 to harvest) |
| 3, 4b, 6, 7, 8, 10 | empty |

The other reasons (no dose, soil application, not mixed, not chosen, biological when chemical is wanted) have no key. They are only in the generator's internal result.

## Harvest in the plan

| # | Date | Days | Source | Page |
|---|---|---|---|---|
| 1 | 23 Feb 2027 | 75 | `variety_duration` | p.9 |
| 2 | 14 Mar 2027 | 75 | `variety_duration` | p.9 |
| 3 | 29 Mar 2027 | 60 | `farmer` | - |
| 4a, 4b, 6, 7, 8 | 13 Feb 2027 | 60 | `farmer` | - |
| 5a, 5b | 15 Dec 2026 | 5 | `variety_duration` | p.9 |
| 10 | unknown | unknown | `unknown` | - |

## Dates

| # | Sown | Day 0 | Crop age | Days to harvest | Day-7 re-check |
|---|---|---|---|---|---|
| 1 | 31 Oct 2026 | 10 Dec 2026 | 30 + 10 = 40 | Uma 115 (p.9) − 40 = 75 | 17 Dec 2026 |
| 2 | 19 Nov 2026 | 29 Dec 2026 | 30 + 10 = 40 | Uma 115 (p.9) − 40 = 75 | 29 + 7 − 31 = **5 Jan 2027** |
| 3 | 14 Dec 2026 | 28 Jan 2027 | 17 + 28 = 45 | 60 (farmer) | 28 + 7 − 31 = **4 Feb 2027** |
| 5a, 5b | 22 Aug 2026 | 10 Dec 2026 | 9 + 30 + 31 + 30 + 10 = 110 | Uma 115 (p.9) − 110 = 5 | 17 Dec 2026 |
| 4a, 4b, 6, 7, 8 | 5 Nov 2026 | 15 Dec 2026 | 25 + 15 = 40 | 60 (farmer) | 22 Dec 2026 |
| 9 | 5 Nov 2026 | 15 Dec 2026 | 25 + 15 = 40 | - | no plan |
| 10 | 5 Nov 2026 | 15 Dec 2026 | 25 + 15 = 40 | unknown: first step is "check the harvest date" | 22 Dec 2026 |

Uma is printed as "115-120", and "Punja 120-135". The lowest number is used, so harvest is assumed early. Counting the days from sowing is an assumption; Table 3 does not say it.

## Gaps

- **5a, ask an expert:** Cartap has no PHI in the POP, so it stays in the plan 5 days before harvest with **no warning** (GAPS B7). "Not printed" does not mean "safe". Malathion, which has a printed PHI of 3 days, is passed over because Cartap comes first by row id.
- **5b is a constructed row set.** It uses two real rows, unchanged, without the other 14. It shows the PHI rule dropping the 7-day product and keeping the 3-day one. A farmer would get plan 5a.
- **4b:** there is no chemical row for bacterial_leaf_blight. Streptocycline is on p.35 as "150 g-1 300 l-1 ha-1" (**unit as printed**). The unit is unclear, so the dose is not entered (GAPS B13, G12).
- **6:** POP p.30 describes hispa but gives no management for it. The only preventive step is the threshold check (p.27).
- **7:** POP has no tungro management. Quinalphos is named against leaf hoppers "if needed" (p.30); using it for tungro is an inference (GAPS G30).
- **8:** downy_mildew has no treatment rows and **no preventive rows**, because it is not in the POP rice chapter (GAPS B2, G20). The preventive list is empty on purpose.
- **Water:** the volumes of p.32 note 4 (insecticides, by crop age) and p.34 note 7 (fungicides) are general, not per product (GAPS B10). 5a, 5b and 7 use note 4 with our age ranges (GAPS G64). Scenarios 3 and 10 are fungicides with no volume entered, so `water_l` is null and the step has the note `plan.water.no_verified_volume`. For 1, 2 and 4a, p.34 says 500 litres without "per hectare"; that comes from the p.358 column header.

## Pages to check in the PDF

| # | Product | Printed dose | Printed page | PDF page |
|---|---|---|---|---|
| 1, 2, 4a | Pseudomonas fluorescens (talc), foliar spray | 10 g per litre | p.36, D. Biocontrol | 44 |
| 1, 2, 4a | Water volume | 500 litres, high volume spraying | p.34 note 7 | 42 |
| 1, 2, 4a | Water volume, "in 500 l water/ha" | column header | p.358 | 366 |
| 1, 2, 5a, 5b | Uma (MO 16), duration | 115-120 days, Punja 120-135 | p.9, Table 3 | 17 |
| 3 | Mancozeb 75 WP | 2 kg per ha | p.35, Table 11 A1 | 43 |
| 5a | Cartap hydrochloride 50 SP | 1 kg per ha | p.31, Table 10 row 4 | 39 |
| 5b | Malathion 50 EC/AF | 1000 ml per ha | p.31, Table 10 row 12 | 39 |
| 5a, 5b, 7 | Waiting periods | quinalphos 7 days, malathion 3 days | p.32 note 6 | 40 |
| 5a, 5b, 7 | Water by crop age, high volume equipment | 200, 300 and 500 l/ha at 30, 45, 60 DAS | p.32 note 4 | 40 |
| 5a | Granules | only up to booting | p.32 note 2 | 40 |
| 7 | Quinalphos 25 EC/AF | 1000 ml per ha, "rice jassids" | p.31, Table 10 row 14 | 39 |
| 7 | Quinalphos against leaf hoppers | "if needed", no dose | p.30 | 38 |
| 10 | Isoprothiolane 40 EC | 750 ml per ha | p.35, Table 11 B7 | 43 |
| 4b | Streptocycline: confirm that the dose unit is unclear | "150 g-1 300 l-1 ha-1" (unit as printed) | p.35, Table 11 C2 | 43 |
| 6 | Hispa: confirm symptoms only, and the threshold | 2 adults or 2 damaged leaves per hill | p.30 and p.27, Table 8 | 38 and 35 |
| 8 | Downy mildew: confirm it is not among the rice diseases | none | p.32-34 | 40-42 |
