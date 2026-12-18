# Member D notes: plan screen text (task D2) and Gate G1

## Question for today's gate

**Do we show field area in cents?** The database stores hectares and `DECISIONS.md` does not mention cents, so the app shows hectares (`plan.area`). If the answer is yes, the conversion (1 ha = 247.1 cents) goes in the renderer. `unit.per_cent` ("per cent") reads like a percentage and needs new wording in that case.

## Design choices for the lead to approve

None of these sentences comes from a source. The English is in `docs/contracts/message_keys.yaml`.

| Item | Text | Key |
|---|---|---|
| Mixing line | "Mix as the product label says." | `plan.step.spray_no_water` (B's key) |
| Chemical disclaimer | "Always read the product label, wear protective gear, and follow the exact dose shown." | `disclaimer.chemical_safety` |
| Call centre disclaimer | "If you are not sure, call the Kisan Call Centre: {phone}." | `disclaimer.kcc` |
| Re-check reminder | "Check the field again on {recheck_date} (Day {day})." | `plan.recheck.notice` |
| Repeat | "Repeat after {interval_days} days." | `plan.repeat.interval` |
| Repeat, with a maximum | "Repeat after {interval_days} days if advised (maximum {max_applications} times)." | `plan.repeat.schedule` |
| Harvest (PHI) warning | "Do not spray {product} within {phi_days} days of harvest." | `plan.phi.warning` |
| Date format | "Tue, 22 Dec" (no year) | `date.short` |

Kisan Call Centre 1800-180-1551: confirmed by Member D from https://mkisan.gov.in/Home/AboutKCC, open 6 AM to 10 PM. It is not in the PDFs in `sources/`.

All Malayalam is `ml_status: draft` and needs a native speaker's review, the doses and safety lines first.

## Where the sample plan's facts come from

| Text | File | Page |
|---|---|---|
| Isoprothiolane 40 EC, 750 ml/ha (1500 ml for 2 ha) | `knowledge/treatments.csv`, `tr_blast_01` | KAU-POP p.35 |
| `unit.ml` (the other units: `rate_unit` in the same file) | `knowledge/treatments.csv` | KAU-POP p.35 |
| Solarised nursery | `knowledge/preventive_measures.csv`, `pv_blast_01` | KAU-POP p.15 |
| Seed treatment | `knowledge/preventive_measures.csv`, `pv_blast_02` | KAU-POP p.14 |

## Missing, and who supplies it

| Missing | Who |
|---|---|
| Cultural step wording for blast. `treatments.csv` has no cultural rows. "Drain away water" (KAU-POP p.29) is for brown plant hopper and "Rogue diseased plants" (p.13) is for seed production. Only the frame `Day {day}: {action_text}` exists. | B, with an expert |
| Water amount: `water_l_per_ha` is empty in every row (GAPS B10, G17) | B, with an expert |
| Repeat interval: `repeat_days` is empty in every row (GAPS B8). No field for a maximum number of sprays. | B |
| Repeat field in a step of `plan.schema.json` | B |
| PHI for blast (GAPS B7, G7). Only quinalphos (7 days) and malathion (3 days) have one, KAU-POP p.32. | B |
| A soil application step: `action` allows only spray, cultural, check, so `tr_blast_04` cannot be shown | B |
| B's keys not yet in the catalogue, including `dx.hispa` and `dx.tungro`. Until merged, a plan for these shows the "Service is temporarily busy" text. | B + D |
| `openapi.yaml` examples use keys that do not exist: `opt.lesion_diamond`, `opt.lesion_oval`, `opt.lesion_streak`, `disease.blast`, `q.lesion_color`, `opt.grey_center`, `opt.brown_all`, `followup.continue_plan`, `followup.escalate_to_kvk` | A |
| Start date in the plan. The app counts dates back from `next_check_date` | A + B |
| Area unit: `DECISIONS.md` names neither cents nor hectares. The app shows hectares | Lead |
| `dx.blast` and `plan.prev.blast.solarised_nursery` have the disease name in Malayalam. The plan heading uses the English name; the result screen and the prevention tip still show the contract's text | Contract owner |
| Approval of `plan.repeat.ask` and of the other new keys in `src/localization/pending_keys.yaml` | B + contract owner |

## Gate G1 demo: use the mock

Checked on 2026-12-16 in Chrome: photo, question 1, question 2, "Likely condition: Rice Blast".

Before each run:

1. Reset the mock: `curl.exe -X POST http://localhost:4010/__mock/reset`. The demo uses one fixed field, so without this a second run gets a 409 error.
2. Open the app in a new private window. Otherwise it resumes the previous case.

### Switching to A's real server

`API_TARGET` sets the server; without it the app uses the mock on port 4010. In PowerShell, in `client/`:

```powershell
$env:API_TARGET = 'http://127.0.0.1:8000'; npm run dev    # A's server
Remove-Item Env:API_TARGET; npm run dev                   # back to the mock
```

Checked once on 2026-12-16, with no database. The connection works, but the server still returns fixed examples. Because of the missing keys above, the three answers and the disease name show "Service is temporarily busy". Not ready for the demo until A changes those keys.
