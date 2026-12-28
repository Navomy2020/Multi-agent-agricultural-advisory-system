# Plan screen (Screen 9)

Code: `src/pages/PlanScreen.tsx`. Data: `GET /health/plan/{case_id}`, sample in `docs/contracts/plan_sample_blast.json`. Plans of B's generator for the tests: `src/pages/fixtures/generator_plans.json`.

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
| "Sample plan", unless the reply has the header `X-Plan-Source: generator` (also kept with the copy on the phone) | | `ui.plan.sample_label` (new) |
| Area, crop age, days to harvest, treatment type | `field.*`, `preference` | `plan.area`, `plan.stage`, `plan.harvest`, `plan.preference` (last three new) |
| Step: day and date | `day_offset`, `next_check_date` | `plan.step.date` (new) |
| Step: product, then quantity in large text | `product`, `quantity`, `unit` | `plan.step.quantity` (new) |
| Step: water, only if given | `water_l` | `plan.step.water` (new) |
| Step: sentence | `text` | as sent |
| Step: harvest warning in red, only if given | `phi_warning` | as sent |
| Step: source | `pop_ref` | `plan.source` (new) |
| After the last step: what to do if the problem stays | | `plan.repeat.ask` (new) |
| Preventive tips, hidden if there are none | `preventive` | `plan.prevention.title` (new), then as sent |
| Disclaimer (one, or a list: all are shown), call button, hours, advisory notice | `disclaimer`, `kcc_number` | as sent, `disclaimer.kcc`, `esc.kcc_*`, `disclaimer.advisory_notice` |

Not shown: `plan_schema_version`, `case_id`, `treatment_id`, `action` (internal).

## Dates

The plan has no start date. Every date is counted from `next_check_date`, the date of the `check` step:
date of a step = `next_check_date` - the check step's `day_offset` + the step's `day_offset`. Sample: 11 Dec - 7 days = 4 Dec for Day 0.
If there is no check step with that date, no dates are added. Today's date is used only for "Saved on".

## Offline

- The page opens through the service worker, which keeps the page, scripts, styles and fonts. It exists only in the production build, and browsers allow it only on `https://` or `localhost`.
- The plan is in `localStorage` (`krishimitra.plan`), for the last case only. It shows at once, and the server's copy replaces it when there is internet.

## What a Day-14 check-in would need (not built)

- `const DAY = 7` in `CheckinScreen.tsx` becomes a value. The mock and the API already accept 14.
- A way to know which check is due: `next_check_date` is only the Day-7 date, and the app does not keep the date of the first check-in. Best from the server.
- A decision by A and C: does every case get Day 14, or only `repeat` and `remind`? The team has not settled "Day 7 only, or 7 + 14" (`openapi.yaml`).
- New text: `fu.action.repeat` says "Day-7 care step". `ui.checkin.title` already takes the day.

## Rules

- Product names as printed on the label, marked `translate="no"` so that a browser does not translate them.
- The app never works out a dose, a water amount or an interval.
