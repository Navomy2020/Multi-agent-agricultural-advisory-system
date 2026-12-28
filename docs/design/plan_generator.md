# Plan generator: design (B6)

Status: DESIGN ONLY, 2026-12-20. No generator code exists yet. Nothing here is expert-reviewed.
Owner: B (knowledge). Readers: A (gateway, calls the generator), C (stage names), D (message keys).

Read for this design (not changed by it): `knowledge/*.csv`, `docs/contracts/plan.schema.json`,
`plan_sample_blast.json`, `check_samples.py` (`check_plan_rules`), `schema.sql` (`treatments`),
`openapi.yaml` (`PlanRequest`, `Plan`), `engine_interface.py` (`growth_stage`), `message_keys.yaml`,
`message_keys_b.yaml`, `data/sources/GAPS.md`, and KAU-POP 2016 printed pp.26, 31-36 (checked on 2026-12-20).

Rules that apply to everything below: a number in a plan comes from `treatments.csv` (which comes from
KAU-POP) or from arithmetic on it. Nothing is guessed. A missing value stays missing and is reported.

## 0. What the data looks like today (this decides the design)

Counts from `knowledge/treatments.csv`, 2026-12-20, 38 rows:

| disease | rows | with rate_per_ha | with rate_per_l | no dose | phi_days set | organic set | water_l_per_ha set | repeat_days set | stage set |
|---|---|---|---|---|---|---|---|---|---|
| blast | 9 | 6 | 1 | 2 | 0 | 0 | 0 | 0 | 0 |
| bacterial_leaf_blight | 3 | 1 | 2 | 0 | 0 | 0 | 0 | 0 | 0 |
| brown_spot | 7 | 5 | 1 | 1 | 0 | 0 | 0 | 0 | 0 |
| bacterial_leaf_streak | 1 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 |
| dead_heart | 16 | 12 | 2 | 2 | 2 | 0 | 0 | 0 | 0 |
| tungro | 2 | 1 | 0 | 1 | 1 | 0 | 0 | 0 | 0 |
| hispa, downy_mildew, bacterial_panicle_blight, normal | 0 | - | - | - | - | - | - | - | - |

What this means:

1. **No row has `organic = true`.** Under the schema rule "NULL is never organic" (`schema.sql`
   comment), an `organic` preference finds nothing today, for every disease.
2. **No row has `water_l_per_ha`** (GAPS B10, G17). Every per-litre row (6 rows: `tr_blast_03`, `tr_bacterial_leaf_blight_01`, `_02`, `tr_brown_spot_06`, `tr_dead_heart_14`, `_15`) is "volume missing".
   Per-hectare rows do not need water for the quantity.
3. **No row has `repeat_days` or a stage range** (GAPS B8, B9). The generator can neither schedule a
   repeat spray nor filter by stage from data today. It must still apply the rules once data exists.
4. **PHI exists on 3 rows only** (quinalphos x2, malathion). Empty PHI means "POP is silent", not "no waiting
   period" (GAPS B7): such rows are kept and the plan carries no PHI warning for them.
5. Four diseases have no treatment rows at all (section 6).

## 1. Inputs

| Input | Type | Source | Notes |
|---|---|---|---|
| `case_id` | string | case | copied to the plan |
| `disease_id` | one of 9 classes | `cases.diagnosis` | `normal` never reaches the generator (A returns 409, `openapi.yaml`) |
| `area_ha` | decimal > 0 | `fields.area_ha` (NUMERIC(10,4)) | all arithmetic in `Decimal`, never float |
| `sowing_date` | date or null | `fields.sowing_date` | null = unknown |
| `today` | date | injected by the caller | makes the generator a pure function, so tests are exact |
| `days_to_harvest` | int >= 0 or null | `PlanRequest` | null = the farmer does not know |
| `preference` | `organic` / `chemical` / `any` | `PlanRequest` | |
| `treatments`, `preventive_measures`, `diseases` | rows | knowledge repo (database, loaded from the CSVs) | read-only |
| `require_review` | bool | server setting, **default false** (decided 2026-12-21) | see D5 in section 9 |

**Crop stage.** `stage_das = (today - sowing_date).days`, or null if there is no sowing date. The stage
name uses the engine's rule and the engine's bounds (`engine/config/stages.yaml`, currently 20 / 55 / 90,
placeholders): `<= 20` seedling, `<= 55` vegetative, `<= 90` reproductive, else ripening. The generator must
call the engine's stage function or read the same config, never keep its own copy of the numbers. A sowing
date after `today`, or more than `max_das` days ago, is the engine's error (A maps it to 422); the generator
treats it as "stage unknown" only if A passes null.

`treatments.stage_min` and `stage_max` are days after sowing (`schema.sql`). They are compared with
`stage_das`, not with the stage name. The stage name is used for the one stage rule that POP states in words (R4).

## 2. Rules, in this order

The generator takes the disease's treatment rows and removes rows with a reason code. Every removal is kept
in an `excluded` list (treatment id + reason code) returned next to the plan, for logs and tests. It is not part
of the plan JSON.

| # | Rule | Reason code | Source of the rule |
|---|---|---|---|
| R1 | Keep only rows with `disease_id` = the diagnosis. | (not listed) | task |
| R2 | If `require_review` is on (it is off by default, D5), drop rows with empty `reviewed_by`. | `not_reviewed` | D5 |
| R3 | Drop a row with neither `rate_per_ha` nor `rate_per_l` (dose not entered, for example the Tebuconazole rows). | `no_dose` | dose rule: no dose, no step |
| R4 | Stage. If `stage_das` is known and the row has `stage_min` and/or `stage_max`: drop if `stage_das < stage_min` or `stage_das > stage_max`. Unknown `stage_das` or empty bounds: keep (no claim). Plus one POP rule in words: a chemical granule (`type = chemical`, `application = soil`) is dropped when the stage name is `ripening`. | `stage` | KAU-POP p.32 note 2 "granular application is recommended only upto the booting stage"; booting is before ripening on any stage table |
| R5 | PHI. If `phi_days` is set and `days_to_harvest` is known: drop if `phi_days > days_to_harvest` (equal is allowed: the Day 0 spray is then exactly `phi_days` before harvest). If `phi_days` is set and `days_to_harvest` is null: keep, and the step carries the PHI warning. If `phi_days` is empty: keep, `phi_warning = null`. | `phi` | KAU-POP p.32 note 6 (via `treatments.csv`); GAPS B7 |
| R6 | Preference. `organic`: keep only `organic = true`. `chemical`: keep only `type = chemical`. `any`: keep all. An empty `organic` is never organic and never non-organic. | `preference` | schema comment on `organic` |
| R6b | Soil rows. Drop a row with `application = soil`: the only step texts say "spray", which is wrong advice for a granule or a soil application. Decided by B on 2026-12-28; soil text is a later item (S4). | `no_soil_text` | no message key for a soil step |
| R7 | Volume. A row with only `rate_per_l` and an empty `water_l_per_ha` cannot be turned into a quantity. It is not guessed. It is listed as `volume_missing` (section 5 says how it reaches the farmer). | `volume_missing` | task; GAPS B10 |
| R8 | One family per plan. If rows of both `chemical` and `biological` type remain, keep only the family of the first row (R9 order). | `mixed_family` | KAU-POP p.334 "do not use along with chemicals" (GAPS G16) |
| R9 | Choose one primary row: the first remaining row by `id`. The plan has one spray product at Day 0. | `not_chosen` | PLACEHOLDER, see D2: POP does not rank products and the CSV order is entry order, not advice |

If something remains after R1-R9, the plan has a spray step (section 3). If nothing remains, section 6.

## 3. Doses and rounding

Let `A` = `area_ha` (Decimal).

**Per-hectare row** (`rate_per_ha` set):
`quantity_exact = rate_per_ha x A`. If the row has a range (`rate_per_ha_max`), use `rate_per_ha`, the lower
printed value (D4). Unit = the row's `rate_unit` (`ml`, `g`, `kg`), no conversion.
`water_l` = null if `water_l_per_ha` is empty (key `plan.step.spray_no_water`, as in the sample plan); otherwise
`round_friendly(water_l_per_ha x A)` (key `plan.step.spray`).

**Per-litre row** (`rate_per_l` set, `rate_per_ha` empty):
`water_exact = water_l_per_ha x A`; `water_l = round_friendly(water_exact)`;
`quantity_exact = rate_per_l x water_l`. Water is rounded first, so that the concentration the farmer mixes
(grams or ml per litre) is exactly the POP value. Only the total drifts. If `water_l_per_ha` is empty: no
number at all, status `volume_missing`.

**A row with both** (none today): use the per-hectare dose.

**Rounding rule (farmer-friendly, PROPOSAL D3).** Round to **2 significant figures, half up**, using `Decimal`.
Never to zero (2 significant figures cannot produce 0 from a positive number). The relative error is always below 5 % (worst case 4.8 %: 10.5 rounds up to 11, and 10.49 rounds down to 10; every other 2-figure value is closer). The same bound holds for `water_l`.
Examples: 1500 -> 1500; 375 -> 380; 262.5 -> 260; 187.5 -> 190; 37.5 -> 38; 6.25 -> 6.3; 0.825 -> 0.83.
It is applied to the final quantity and to `water_l`, not to the rate. The unit stays as in the CSV, no
conversion to litres or kg in v1 (the display layer may format 1500 ml as 1.5 L). Why 2 significant figures
and not "to the nearest 10": it works the same for 5 ml and for 20 kg, and it is easy to state and to test.

Consequence for the checker: `check_plan_rules` today requires `quantity == rate_per_ha x area_ha`
within 1e-6. It must call the same `round_friendly` function, and for a per-litre step check
`quantity == rate_per_l x water_l`.

## 4. Schedule

| Day | Step | When it exists |
|---|---|---|
| 0 | the spray (`action: spray`), or the cultural steps of section 6 | always |
| 7 | re-check (`action: check`, key `plan.recheck.notice`) | `days_to_harvest` is null or >= 7. If `days_to_harvest` < 7, the re-check day is `days_to_harvest` and no repeat is planned. |
| `repeat_days` | the same product again (`action: spray`) | only if the primary row has `repeat_days`, and `repeat_days + phi_days <= days_to_harvest` (when both are known), and not after Day 14 |

- `next_check_date = today + re-check day`. It equals the `recheck_date` parameter of the re-check step
  (`check_plan_rules` already tests this).
- The brief says "Day 7-10". The engine accepts follow-ups on day 7 or 14 only (`FollowupDay`), so the plan
  says Day 7 and the app can allow the check up to Day 10. If you want Day 10 in the plan, A and C must change
  `FollowupDay` (D6).
- **No row has `repeat_days` today**, so no repeat is ever scheduled today. Whether to repeat is decided by the
  Day-7 follow-up (C's follow-up rule), not by this plan. The generator must not use the 15 / 30 / 45 / 60 DAT list
  of the IPM package (p.38, GAPS G28) as a repeat interval.
- POP also says: first insecticide spray 15-20 days after transplanting and again at the boot leaf stage (p.26,
  dead_heart). That is DAT and a growth event, not days from the plan. It is not scheduled (GAPS G25).

## 5. Output

The result is the plan JSON (`plan_schema_version "1"`), plus `excluded`. It follows `plan.schema.json` except for
`disclaimer`, which is a list (D7/S3, accepted by B on 2026-12-28 as a written diff; the schema file is not changed yet).
Do not connect the generator to the backend before that change merges: the backend would reject every plan.

| Field | Value |
|---|---|
| `case_id`, `disease_id`, `preference` | as given |
| `field` | `area_ha` (number), `stage_das` (int or null), `days_to_harvest` (int or null) |
| `steps[]` | see below, in `day_offset` order |
| `preventive[]` | the disease's rows of `preventive_measures.csv` -> `{key: text_key, params: {}}`, in id order. The schema has no `pop_ref` on a message; the page is in the CSV. |
| `next_check_date` | section 4 |
| `disclaimer[]` | a list, in this order: (1) `disclaimer.draft_pop_2016`, on every plan (D5); (2) `disclaimer.chemical_safety`, only when a selected step's row has `type = chemical` in `treatments.csv`. A chemical row that was excluded does not count. The safety text is never put in `preventive`. |
| `kcc_number` | `1800-180-1551` (constant in the schema) |

**Spray step** (all fields required by the schema):
`day_offset`, `action: spray`, `treatment_id`, `product` (exactly as in the CSV), `quantity`, `unit` = `unit.<rate_unit>`,
`water_l` (null or number), `phi_warning` (`{key: plan.phi.warning, params: {phi_days, product}}` or null),
`pop_ref` = the row's `pop_ref` copied unchanged, `text`:
`plan.step.spray_no_water` {day, product, qty, unit} or `plan.step.spray` {day, product, qty, unit, water_l};
for tungro always `plan.step.spray_vector_no_water` {day, product, qty, unit}.
Text params must equal the step's own fields (checker rule).

**`pop_ref` on every step.** Spray steps and POP-based cultural steps carry the CSV's `pop_ref`. Two kinds of step
have no POP page to cite and carry none (the schema allows it): the `contact_kvk` / `no_organic_option` step, and the re-check
step's *timing*. The re-check step does carry the disease's own page (`diseases.pop_ref`) as `pop_ref`, because
that page is what the farmer compares the leaves with; the 7 days are a project rule (`ENGINE.md` section 10: MVP follow-up on Day 7), not a POP
value. A generator test must fail on any spray step without `pop_ref`.

**Volume missing, in the plan.** `plan.schema.json` requires `quantity > 0` on every spray step, so a per-litre
step with no volume cannot be written without inventing a number. Until the schema changes (S1), the generator keeps
the row out of `steps`, records `volume_missing` in `excluded`, and if it was the only candidate the plan takes the
no-treatment path of section 6. S1 is the proper fix: see section 9.

**Validation.** The generator does not validate its own output. The tests do: every plan against `plan.schema.json` with
the `disclaimer` change applied in memory, and every message key and its params against `message_keys.yaml` and
`message_keys_b.yaml`. `check_plan_rules` in `check_samples.py` is not used yet: it rejects rounded quantities and
cannot read a `disclaimer` list (C1). The backend validates again before it saves a plan.

### Message keys

Keys the generator uses:

| Key | Declared in | Params | Used for |
|---|---|---|---|
| `plan.step.spray` | `message_keys.yaml` | day, product, qty, unit, water_l | spray with a water volume |
| `plan.step.spray_no_water` | `message_keys.yaml` | day, product, qty, unit | spray without a water volume |
| `plan.step.spray_vector_no_water` | `message_keys_b.yaml` | day, product, qty, unit | tungro: the spray is against the green leafhopper that carries the virus, not against the virus (GAPS G30) |
| `plan.step.contact_kvk` | `message_keys_b.yaml` | none | no usable treatment (section 6) |
| `plan.step.no_organic_option` | `message_keys_b.yaml` | none | preference `organic` and the disease has no `organic = true` row; replaces `contact_kvk` |
| `plan.recheck.notice` | `message_keys.yaml` | recheck_date, day | re-check step |
| `plan.phi.warning` | `message_keys.yaml` | phi_days, product | `phi_warning` of a spray step |
| `plan.prev.*` | `message_keys.yaml` or `message_keys_b.yaml` | none | `preventive[]`: every `text_key` in `preventive_measures.csv` |
| `disclaimer.draft_pop_2016` | `message_keys_b.yaml` | none | `disclaimer[0]`, every plan |
| `disclaimer.chemical_safety` | `message_keys.yaml` | none | `disclaimer[1]`, chemical step only |

A key that is only in `message_keys_b.yaml` must be merged into `message_keys.yaml` before the app can show it.
There is no `plan.step.spray_vector` (with water): no tungro row has a water volume.

## 6. Edge cases

| Case | Treatment rows | Plan |
|---|---|---|
| `normal` | none | no plan. A returns 409 (`openapi.yaml`). The generator raises `NoPlanForNormal` if called. |
| `downy_mildew` | 0 rows (GAPS B2, G20; the KAU-POP rice chapter does not cover it) | no spray. `steps` = [`cultural` Day 0 `plan.step.contact_kvk`, check Day 7]. `preventive` = [] (no row exists). Disclaimer `disclaimer.draft_pop_2016`. |
| `bacterial_panicle_blight` | 0 rows (GAPS B1, G19) | same as downy_mildew |
| `hispa` | 0 rows (GAPS B4, G32); one preventive row (`pv_hispa_01`, threshold check, p.27) | `contact_kvk` step + Day 7 check; `preventive` = [`pv_hispa_01`] |
| `bacterial_leaf_streak` | 1 row, no dose (GAPS B13, G18) | R3 removes it -> same as downy_mildew; no preventive row exists |
| Insect classes: `dead_heart` | 16 rows, pest rows from Table 10 (insecticides) and the eco-friendly list | the normal path. POP says Table 10 doses are for booting and beyond and "can be reduced" earlier, with no amount (p.32); the generator uses the printed dose and cannot say more (GAPS G25). |
| `tungro` | 2 rows, both vector control (quinalphos; imidacloprid has no dose) | normal path, but the step text uses `plan.step.spray_vector_no_water`, so the farmer is not told the spray cures the virus. After R3 only quinalphos remains (PHI 7 days). |
| Every row removed by R2-R8 | rows exist, none usable | the no-treatment path above, because a plan needs at least one step. The reason codes in `excluded` tell A and the logs why. |
| `preference = organic`, today's data | all `organic` empty | every disease takes the no-treatment path (section 0, point 1). This is correct under the schema rule, and it is the biggest practical gap: D1. |
| `days_to_harvest = 0` | any | all rows with `phi_days` are removed (R5); the rest is kept. The re-check day is 0. |
| `stage_das` null | any | R4 only drops granules if the stage name is known; with no sowing date nothing is dropped. |
| Area very small (for example 0.01 ha) | any | quantities stay positive (2 significant figures never gives 0). |

## 7. Hand calculations (these become the B6 tests)

Fixed inputs for all three: `today = 2026-12-20`, `case_id = TEST-0001`, `sowing_date = 2026-11-05`
(so `stage_das = 25 + 20 = 45`, stage `vegetative`), `plan start = Day 0`, `next_check_date = 2026-12-27`.
Each test calls the dose and filter step on one named row, not the whole selection (selection is tested separately).

### T1. Per-hectare chemical row, with PHI: `tr_dead_heart_07`

Row (checked on printed p.31, Table 10 row 14, and p.32 note 6): Quinalphos 25 EC/AF, chemical, spray,
`rate_per_ha = 1000`, `rate_unit = ml`, `phi_days = 7`, `water_l_per_ha` empty, `pop_ref = KAU-POP p.31-32`.

| Case | area_ha | days_to_harvest | Calculation | Expected |
|---|---|---|---|---|
| T1a | 1.5 | 70 | 1000 x 1.5 = 1500; 2 s.f. = 1500 | kept; `quantity 1500`, `unit.ml`, `water_l null`; text key `plan.step.spray_no_water` with qty 1500; `phi_warning` = `plan.phi.warning` {phi_days 7, product "Quinalphos 25 EC/AF"} |
| T1b | 0.375 | 70 | 1000 x 0.375 = 375; 3.75 half up -> 3.8 -> 380 | `quantity 380` |
| T1c | 1.5 | 7 | 7 > 7 is false | kept, `phi_warning` present |
| T1d | 1.5 | 5 | 7 > 5 | removed, reason `phi`; if it was the only candidate, the no-treatment path |
| T1e | 1.5 | null | harvest unknown | kept, `phi_warning` present |
| T1f | 1.5 | 70, preference `organic` | `organic` is empty | removed, reason `preference` |

### T2. Per-litre row: `tr_blast_03`

Row: Pseudomonas fluorescens, biological, spray, `rate_per_l = 10`, `rate_unit = g`, `water_l_per_ha` empty,
`pop_ref = KAU-POP p.36` ("Foliar spray (10 g l-1) one month after transplanting").

| Case | Inputs | Calculation | Expected |
|---|---|---|---|
| T2a | area 2, CSV as it is today | `water_l_per_ha` empty | **no quantity**; status `volume_missing`; `excluded` = [`tr_blast_03`, `volume_missing`]; never a number |
| T2b | area 2, TEST FIXTURE `water_l_per_ha = 500` | water = 500 x 2 = 1000 -> 2 s.f. 1000; quantity = 10 x 1000 = 10000 g -> 10000 | `water_l 1000`, `quantity 10000`, `unit.g`, key `plan.step.spray` with water_l 1000 |
| T2c | area 0.35, same fixture | water = 500 x 0.35 = 175 -> 2 s.f. half up = 180; quantity = 10 x 180 = 1800 g -> 1800 | `water_l 180`, `quantity 1800` (concentration still exactly 10 g per litre) |

The fixture value 500 is printed in KAU-POP p.34 note 7 ("Use 500 litres of water for high volume spraying and
200 litres for low volume spraying") for other fungicide sprays. It is **not** accepted as data: whether it may be
used for blast and the other diseases is GAPS B10, an expert question (D1b). The test shows the arithmetic only.

### T3. Organic row: `tr_dead_heart_16`

Row: Azadirachtin 1%, biological, spray, `rate_per_ha = 750`, `rate_unit = ml`, `phi_days` empty,
`water_l_per_ha` empty, `pop_ref = KAU-POP p.26` ("Azadirachtin 1% @ 750ml/ha", eco-friendly list of the stem borer
section). In the CSV `organic` is empty, because POP does not use the word organic for it. So there are two parts:

| Case | Inputs | Calculation | Expected |
|---|---|---|---|
| T3a | CSV as it is today, preference `organic`, area 2 | `organic` empty is not true | removed, reason `preference`; plan takes the no-treatment path (stem borer has 4 preventive rows, so `preventive` has 4 entries and the `contact_kvk` step is present) |
| T3b | TEST FIXTURE `organic = true`, preference `organic`, area 2 | 750 x 2 = 1500 ml -> 1500 | kept; `quantity 1500`, `unit.ml`, `phi_warning null` (POP gives no PHI), `water_l null`, `pop_ref "KAU-POP p.26"` |
| T3c | same fixture, preference `chemical` | `type = biological` | removed, reason `preference` |

T3b must be replaced by a real row as soon as D1 is decided (some row gets `organic = true` from a POP sentence).

## 8. Tests of the generator (B6): `knowledge/tests/test_generator.py`

1. T1a-f, T2a-c and T3a-c above. Since D1 and D1b the data differs from section 7: T2a and T3a use a fixture (water volume empty, `organic` empty); T2b, T2c, T3b and T3c use the real rows. T1f and T3a expect `plan.step.no_organic_option`.
2. Rounding table: 1500, 375, 262.5, 187.5, 37.5, 6.25, 0.825, 0.0149 (-> 0.015), and a check that no positive input rounds to 0.
3. Stage: DAS 20 / 21 / 55 / 56 / 90 / 91 give seedling, vegetative, vegetative, reproductive, reproductive, ripening; equals the engine's function on the same inputs.
4. R4 granule at `ripening` is removed with reason `stage`; at an earlier stage with reason `no_soil_text` (R6b). No soil row is ever a spray step.
5. Every disease class with every preference: the output validates against `plan.schema.json` with the `disclaimer` list applied in memory; `normal` raises.
6. downy_mildew, bacterial_panicle_blight, hispa, bacterial_leaf_streak: no spray step, a `contact_kvk` step (`no_organic_option` when the preference is `organic`), a Day 7 check.
7. tungro: step text key is `plan.step.spray_vector_no_water`, and its text says the spray is against the leafhopper, not the virus.
8. Each spray step has `pop_ref`, equal to the CSV; no step has a field the schema forbids.
9. Same inputs twice give the same JSON (no clock, no randomness).
10. `excluded` lists every removed row with a reason; the removed rows are exactly the ones the rules name.
11. `disclaimer`: a chemical step gives [`draft_pop_2016`, `chemical_safety`] in that order; a biological step, or no spray step, gives [`draft_pop_2016`] only. No `disclaimer.*` key is ever in `preventive`.
12. Every message key in a plan is declared, with exactly the params it declares.

## 9. Decisions and open items

D1, D1b and D7/S3 were decided on 2026-12-28 and K1 is done (9.1b). The contract PR for D7/S3 with A and D is pending (9.3).

### 9.1 Decided by B on 2026-12-21

| # | Decision |
|---|---|
| D3 | Rounding stays at 2 significant figures, half up, no unit conversion. The maximum relative error is below 5 % (4.8 % worst case), stated in section 3. |
| D5 | `require_review = false`. Every plan carries `disclaimer.draft_pop_2016` (key added to `message_keys_b.yaml`, English text as decided, Malayalam empty). |

### 9.1b Decided by B on 2026-12-28

| # | Decision |
|---|---|
| D1 | `organic = true` on 9 rows, after B checked the quotes on the PDF pages (`sources/pop2016.pdf`; printed page = PDF page - 8): `tr_blast_03`, `tr_blast_04`, `tr_bacterial_leaf_blight_02`, `tr_bacterial_leaf_blight_03`, `tr_brown_spot_06`, `tr_brown_spot_07` (Pseudomonas fluorescens, "biocontrol", printed p.36 = PDF p.44) and `tr_dead_heart_14`, `_15`, `_16` ("eco friendly management of rice stem borer", printed p.26 = PDF p.34). Not on `tr_bacterial_leaf_blight_01` (fresh cowdung extract, p.34 note 1): the only "Organic Management" wording for it is the p.393 annexure (item 2, "Management of Bacterial Leaf Blight (BLB)"), whose 2 % doses differ from the row (GAPS G14). Each changed row's `notes` says: "organic = true because POP p.26/p.36 lists it as eco-friendly/biocontrol; the word organic is not used." Effect: an `organic` preference now has candidates for blast, bacterial_leaf_blight, brown_spot and dead_heart; tungro, hispa, bacterial_leaf_streak, downy_mildew and bacterial_panicle_blight still have none (plan step `plan.step.no_organic_option`). Section 0 point 1, the section 6 organic row and T3 (section 7) describe the data before this decision. |
| D1b | `water_l_per_ha = 500` on `tr_blast_03`, `tr_bacterial_leaf_blight_02` and `tr_brown_spot_06` only (Pseudomonas fluorescens foliar spray, 10 g/l), after B checked printed p.34 note 7 (PDF p.42): "Use 500 litres of water for high volume spraying and 200 litres for low volume spraying". 500 and not 200: the POP dose is per litre, so the volume changes only the total, never the strength; and Appendix 10, printed p.358 (PDF p.366), uses "500 l water/ha" as its reference, the only printed link of either value to "per ha". `pop_ref` stays `KAU-POP p.36` (the dose page). Each row's `notes` says: "general spray volume, p.34 note 7 (500 L high volume; the note does not say per hectare) and p.358 Appendix 10 (500 l water/ha reference); fungicide volume applied to a biocontrol spray; not disease-specific". Not on `tr_bacterial_leaf_blight_01` (cowdung extract) or `tr_dead_heart_14`, `_15` (insecticide volumes follow p.32 note 4 and change with crop age): these stay `volume_missing`. |
| D7/S3 | `disclaimer` becomes a list: `disclaimer.draft_pop_2016` first, then `disclaimer.chemical_safety` only when a selected step has `type = chemical`. Accepted by B as a written diff to `plan.schema.json`; the file itself is not changed. The generator already builds the list. The safety text is not put in `preventive`. Contract PR with A and D: pending (9.3). |
| K1 | Done: `plan.step.contact_kvk`, `plan.step.no_organic_option` and `plan.step.spray_vector_no_water` are declared in `message_keys_b.yaml` (English only, Malayalam empty). |

T2b (section 7): its fixture value `water_l_per_ha = 500` now matches the real data for these three rows, so T2b can use `tr_blast_03` as it is in the CSV; T2a (CSV as it is, `volume_missing`) must now use a fixture with `water_l_per_ha` empty.

### 9.2 Lists for B to confirm before any treatment row changes (9.2a decided as D1 and 9.2b as D1b on 2026-12-28; 9.2c not changed)

Pages are printed KAU-POP 2016 page numbers (PDF page minus 8). Text was extracted from the PDF; no page image
was rendered here, so B should check the quoted wording on the page.

**(a) Organic: biological and biocontrol options for our classes.** POP never writes "organic" next to any of
these rows. Three kinds of wording exist:

| Wording in POP | Page | Rows in `treatments.csv` | Classes |
|---|---|---|---|
| "biocontrol agents" (Pseudomonas fluorescens, talc formulation: seed 10 g/kg, soil 2.5 kg/ha one week after transplanting, foliar spray 10 g/l one month after transplanting; "effective for the management of blast, sheath blight, brown spot, sheath rot, glume discolouration and bacterial blight") | p.36; p.333-334 repeat it (ad hoc recommendation); p.334: "Chemical fertilizers and plant protection chemicals should not be used along with biocontrol agents" | `tr_blast_03`, `tr_blast_04`, `tr_bacterial_leaf_blight_02`, `_03`, `tr_brown_spot_06`, `_07` | blast, bacterial_leaf_blight, brown_spot |
| "In Organic Management spraying cowdung extract 2% + Pseudomonas fluorescens 2%" (Annexure "Rice and Pulses", item 2, "Management of Bacterial Leaf Blight (BLB)") | p.393 | `tr_bacterial_leaf_blight_01` (cowdung extract 20 g/l, p.34 note 1) and `_02`. The p.393 doses (2 %) differ from the rows (GAPS G14). | bacterial_leaf_blight |
| "eco friendly management of rice stem borer": fish jaggery extract 6 ml/l, Beauveria bassiana 10 g/l, Azadirachtin 1 % 750 ml/ha (also Bacillus thuringiensis 200 g/ha, chitin-based Pseudomonas 2.5 kg/ha, Trichogramma 1 lakh/ha, not in the CSV, GAPS G24) | p.26 (repeated for other pests on p.28-29; IPM package p.38) | `tr_dead_heart_14`, `_15`, `_16` | dead_heart |

- Trichoderma viride appears only for sheath blight (p.36, p.333), which is not one of our classes: no row.
- No biological or organic option is printed for tungro, hispa, bacterial_leaf_streak, downy_mildew or bacterial_panicle_blight.
- Word "organic" in the rice pages: p.34 note 6 (azadirachtin for sheath blight, not our class) and p.393 (above). P.38 says "organic/inorganic insecticides" in a precaution about releasing Trichogramma, without naming a product.
- Question for B: set `organic = true` on which of these rows? Only the p.393 wording uses the word, and its doses conflict with the rows. If you accept "biocontrol / eco friendly" as organic, the rows are the ten in the table; if not, only a p.393 row after the dose conflict is settled.

**(b) Water volume.** The only standard volume for rice fungicide spraying is in the notes after the disease pages
(printed p.34, note 7, right-hand column). Exact text:

> 7. Spraying of recommended fungicide, preferably dithio carbamate before the heading stage of the crop may be followed for the control of false smut and leaf scald diseases. Wherever control measures are adopted for sheath blight and sheath rot diseases, separate fungicide spraying is not needed for the control of leaf scald and false smut. Use 500 litres of water for high volume spraying and 200 litres for low volume spraying. It is advisable to use different fungicies recommended on a rotational basis than using the same fungicide continuously.

Limits of this text, for B's check on the page image: it sits in a note about false smut, leaf scald, sheath blight
and sheath rot, not about blast, bacterial blight or brown spot; it does not say "per hectare" (the appendix header,
p.358, assumes "500 l per ha water"); it gives two volumes, so a choice (high or low) is needed. The insecticide
volumes are different and depend on crop age: p.32 note 4, "200, 300 and 500 l/ha of spray fluid at 10, 25, 45 DAT
or 30, 45, 60 DAS respectively for high volume spray equipment", and note 5, 90 / 120 / 180 l/ha for low volume with
the same quantity of insecticide.

Proposal, if B accepts it: `water_l_per_ha = 500` (high volume), `pop_ref = KAU-POP p.34`, on the fungicide and
bactericide per-litre rows `tr_blast_03`, `tr_bacterial_leaf_blight_02`, `tr_brown_spot_06`. Not on
`tr_bacterial_leaf_blight_01` (cowdung extract is not a fungicide) and not on `tr_dead_heart_14` and `_15` (their
volume would follow p.32 note 4, which changes with crop age and does not fit one column). With 500, a farmer with
a low-volume sprayer who follows the plan mixes more than needed, at the right strength; it is a choice B should
make knowingly.

**(c) Repeat interval and timing words, for our treatments.** None of these is a repeat interval in days after the first spray.

| Disease / treatment | Words in POP | Page |
|---|---|---|
| dead_heart, insecticides (cartap, quinalphos, carbosulfan, fipronil, chlorantraniliprole, flubendiamide, indoxacarb, malathion, spinosad) | "apply any one of the following insecticides first 15-20 days after transplantation and then at the boot leaf stage keeping minimum water level" (where stem borer is a serious pest in all seasons) | p.26 |
| dead_heart, granules | "Granular application is recommended only upto the booting stage" | p.32 note 2 |
| dead_heart, insecticides | "Dosage applies to the crop stage of booting and beyond. For early stages the quantity of insecticides can be reduced" (no amount) | p.32 (footnote to Table 10) |
| quinalphos, malathion | "Waiting periods for quinalphos and malathion are 7 and 3 days respectively" | p.32 note 6 |
| dead_heart, Azadirachtin 1 % | "Spray with azadirachtin 1% at 15, 30, 45 and 60 DAT" (IPM package, whole rice crop) | p.38 |
| dead_heart, Trichogramma | released 15-30 days after transplantation or 25-30 days after sowing; "carried out at weekly intervals"; "a gap of 7 days has to be given" between an insecticide and the next release | p.38 |
| bacterial_leaf_blight, bleaching powder | "particularly in the kresek stage" (kresek: nurseries and up to 3-4 weeks after transplanting, p.33) | p.34 note 2 |
| bacterial_leaf_blight, antibiotics | "before application of antibiotics ... confirm the disease by observing the bacterial ooze" | p.34 note 3 |
| bacterial_leaf_blight, copper hydroxide 2 g/l | "seed treatment, seedling dip and foliar applications at 30 and 45 DAT (Adhoc recommendation)"; "Streptocycline 250 ppm at the onset of the disease" | p.393 |
| blast, brown_spot, bacterial_leaf_blight, Pseudomonas fluorescens | soil application "one week after transplanting", foliar spray "one month after transplanting" | p.36 |
| fungicides in general | "advisable to use different fungicides ... on a rotational basis than using the same fungicide continuously" | p.34 note 7 |
| Table 11 (blast, brown spot) | no timing words; "panicle emergence" appears only for false smut, glume discolouration and sheath rot rows | p.34-35 |
| tungro, hispa | no treatment timing | - |

Ranges and counts for fields B may fill later (not filled now): `repeat_days` has no source for any of our rows;
`stage_min` / `stage_max` could only come from DAT or stage words above, and the DAT-to-DAS conversion and the
"boot leaf stage" have no day numbers in POP (GAPS G25). Timing for `tr_blast_03`, `tr_blast_04` and the other
Pseudomonas rows (one week and one month after transplanting) is the one clear candidate for a stage range, once B
decides how DAT maps to DAS for direct-sown crops.

### 9.3 Still open

| # | Question | Who | Effect if not decided |
|---|---|---|---|
| D2 | Which product is the primary one when several remain? POP does not rank. | expert | the first row by id is used, which is arbitrary |
| D4 | A dose range (`rate_per_ha_max`): lower value is used. Right? (one row today, `tr_brown_spot_03`, 800-1000 ml) | expert | |
| D6 | Day 7 vs Day 7-10 for the re-check (section 4). | A + C | |
| S1 | Schema change so that "volume missing" can be shown: for a spray step, allow `quantity` to be absent and add `rate_per_l` (number), `volume_missing` (true). The text key would say "mix X per litre of water; ask your officer for the volume". Not applied; this task does not change `plan.schema.json`. | A, D, B | per-litre rows stay out of the plan |
| S2 | Optionally an `alternatives` list (other eligible treatment ids), so the app can show a choice. | A, D | one product only |
| D7/S3 | Contract PR for the `disclaimer` list (decided by B, 9.1b): schema, sample plan, `openapi.yaml` example, `check_plan_rules` and the app's plan screen must change together. | A, D, B | the backend rejects every plan from the generator, so it cannot be connected |
| S4 | Later item: a step text for soil application (granules, Pseudomonas soil treatment), and how the app shows it. Then R6b goes away. | B, D | soil rows stay out of the plan as `no_soil_text` |
| C1 | `check_samples.py` `check_plan_rules`: use `round_friendly`, the per-litre formula, and the vector-control keys. | B | the checker rejects correct plans |
