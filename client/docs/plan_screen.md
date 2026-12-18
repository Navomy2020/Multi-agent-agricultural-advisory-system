# Plan screen (Screen 9)

Code: `src/pages/PlanScreen.tsx`. Data: `GET /health/plan/{case_id}`, sample in `docs/contracts/plan_sample_blast.json`.

## Flow

Result screen -> "View treatment plan" -> two questions (only if no plan exists yet) -> plan.

- The app sends `GET` first. 409 means that no plan exists yet, so the two questions are shown and sent with `POST`.
- `POST` answers 409 if an earlier try arrived but its reply was lost. The app then uses `GET`.
- A healthy leaf (`normal`) or an unconfirmed result has no button to this screen.

## The two questions (extra scope)

Kind of treatment (organic, chemical, either) and days until harvest (a whole number, or "I do not know", which sends `null`). Nothing is preselected.

## The plan, top to bottom

| Part | From the plan | Key |
|---|---|---|
| Heading | `disease_id`, always in English | `plan.header` |
| "Saved on", only for the copy on the phone | | `plan.saved_on` (new) |
| Area, crop age, days to harvest, treatment type | `field.*`, `preference` | `plan.area`, `plan.stage`, `plan.harvest`, `plan.preference` (last three new) |
| Step: day and date | `day_offset`, `next_check_date` | `plan.step.date` (new) |
| Step: product, then quantity in large text | `product`, `quantity`, `unit` | `plan.step.quantity` (new) |
| Step: water, only if given | `water_l` | `plan.step.water` (new) |
| Step: sentence | `text` | as sent |
| Step: harvest warning in red, only if given | `phi_warning` | as sent |
| Step: source | `pop_ref` | `plan.source` (new) |
| After the last step: what to do if the problem stays | | `plan.repeat.ask` (new) |
| Preventive tips, hidden if there are none | `preventive` | `plan.prevention.title` (new), then as sent |
| Disclaimer, call button, hours, advisory notice | `disclaimer`, `kcc_number` | as sent, `disclaimer.kcc`, `esc.kcc_*`, `disclaimer.advisory_notice` |

Not shown: `plan_schema_version`, `case_id`, `treatment_id`, `action` (internal).

## Dates

The plan has no start date. Every date is counted from `next_check_date`, the date of the `check` step:
date of a step = `next_check_date` - the check step's `day_offset` + the step's `day_offset`. Sample: 11 Dec - 7 days = 4 Dec for Day 0.
If there is no check step with that date, no dates are added. Today's date is used only for "Saved on".

## Offline

- The page opens through the service worker, which keeps the page, scripts, styles and fonts. It exists only in the production build, and browsers allow it only on `https://` or `localhost`.
- The plan is in `localStorage` (`krishimitra.plan`), for the last case only. It shows at once, and the server's copy replaces it when there is internet.

## Rules

- Product names as printed on the label, marked `translate="no"` so that a browser does not translate them.
- The app never works out a dose, a water amount or an interval.
