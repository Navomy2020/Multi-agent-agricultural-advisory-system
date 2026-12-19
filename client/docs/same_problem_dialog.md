# "Is this the same problem?" dialog (sketch, build on Day 10)

Contract: `docs/contracts/openapi.yaml`, `POST /health/diagnose`. The mock already behaves like this (`mock/server.mjs`).

## When

The farmer sends photos and the field already has an open case: `409` with `error_code: OPEN_CASE_EXISTS`. The case to ask about is `message.params.case_id` (and its `state`). Keep the photos on the phone.

## Screen

```
 +----------------------------------------------+
 |  You already have a leaf check open for      |
 |  this field. Is this the same problem?       |
 |                                              |
 |  [ Yes, the same problem ]   <- same_problem=true
 |  [ No, a new problem     ]   <- same_problem=false
 +----------------------------------------------+
```

Two big buttons, no third choice. Closing the dialog keeps the photos and sends nothing.

## Calls

Re-send the same photos as multipart with the field's `field_id`, `existing_case_id` = the `case_id` from the 409 and `same_problem` = `true` / `false`. Never send `case_id` together with these (400).

| Answer | Server | Screen next |
|---|---|---|
| Yes | open case resumed; `PLAN_ISSUED` becomes `FOLLOW_UP`, other states stay | `next` of the reply: a question, or the saved plan / follow-up |
| No | open case `SUPERSEDED`, a new case starts | `next` of the reply, as after a normal diagnose |
| 409 `CASE_WRONG_STATE` | the case closed in the meantime | go back to the photo screen, show `err.case_wrong_state` |

## Keys needed (none of this text exists yet)

| Proposed key | English |
|---|---|
| `err.open_case_exists` | exists in `openapi.yaml`, **missing from `message_keys.yaml`** (a placeholder is in `src/localization/pending_keys.yaml`) |
| `ui.same_problem.title` | "You already have a leaf check open for this field. Is this the same problem?" |
| `ui.same_problem.yes_btn` | "Yes, the same problem" |
| `ui.same_problem.no_btn` | "No, a new problem" |

`common.yes` and `common.no` exist already, but the question needs full sentences on the buttons.
