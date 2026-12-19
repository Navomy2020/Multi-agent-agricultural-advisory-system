# Case state machine: design (A5, part 1)

Status: implemented. State machine: `backend/app/cases/state_machine.py` (Day 8).
One-open-case rule and "same problem?" flow: `backend/app/cases/service.py` (Day 9, section 5).
Owner: A (backend + integrator). Reviewers: C (engine), D (app).

Sources (all read-only, not changed by this doc):
`docs/contracts/schema.sql`, `docs/contracts/openapi.yaml`, `docs/contracts/engine_interface.py`,
`docs/contracts/ENGINE.md`, `docs/contracts/DECISIONS.md`, `docs/contracts/DAY0_REVIEW_REPORT.md`.

## 0. Words used in this doc

- **Case**: one diagnosis episode for one field (a row in `cases`).
- **State**: the value of `cases.state`. Exactly one at a time.
- **Transition**: the case moves from one state to another (or back to the same one).
- **Trigger**: what causes a transition: an API call from the app, a gate result, an engine
  result, or a daily background job.
- **Open state**: any state except `CLOSED`, `ESCALATED`, `SUPERSEDED`. The database allows
  only **one open case per field** (`uq_cases_one_open_per_field` in `schema.sql`).
- **Terminal state**: `CLOSED`, `ESCALATED`, `SUPERSEDED`. Nothing leaves them.
- **Passing state**: `NEW`, `GATED`, `PREDICTED`. The case passes through them inside one
  `POST /health/diagnose` request and never waits in them (see section 3.1).
- **Transaction**: a group of database writes that are saved all together or not at all.

## 1. States

Exactly the `case_state` enum in `schema.sql` (and `CaseState` in `openapi.yaml`):

| State | Open? | Meaning | Waits for |
|---|---|---|---|
| `NEW` | yes | Case row created, photos stored | nothing (passing state) |
| `RETAKE` | yes | The input gate refused the photo(s) | a new photo from the farmer |
| `GATED` | yes | A photo passed the input gate | nothing (passing state) |
| `PREDICTED` | yes | CNN ran; `top3` saved | nothing (passing state) |
| `ASKING` | yes | Engine asked a clarifying question | the farmer's answer |
| `CONFIRMED` | yes | Engine is sure of the disease | plan request (preference + days to harvest) |
| `PLAN_ISSUED` | yes | Treatment plan given | the next check date |
| `FOLLOW_UP` | yes | A check-in is due (Day 7 / Day 14) | the follow-up answers |
| `CLOSED` | no | Finished normally (healthy, cured, or abandoned) | - |
| `ESCALATED` | no | Handed to KVK / expert | - (the KVK side is tracked in `escalations.status`) |
| `SUPERSEDED` | no | Replaced by a newer case on the same field | - |

## 2. Diagram

```mermaid
stateDiagram-v2
    [*] --> NEW: POST /health/diagnose (no case_id)

    NEW --> GATED: gate passes
    NEW --> RETAKE: gate refuses
    RETAKE --> RETAKE: new photo refused again
    RETAKE --> GATED: new photo passes

    GATED --> PREDICTED: CNN top3 + engine.start()

    PREDICTED --> CONFIRMED: Confirm (>= 0.85, 0 questions)
    PREDICTED --> ASKING: Ask (image mode)
    PREDICTED --> ASKING: Ask (symptom-only, OOD or low CNN)
    PREDICTED --> ESCALATED: Escalate

    ASKING --> ASKING: answer, engine Ask
    ASKING --> CONFIRMED: answer, engine Confirm
    ASKING --> ESCALATED: answer, engine Escalate

    CONFIRMED --> PLAN_ISSUED: POST /health/plan
    CONFIRMED --> CLOSED: diagnosis = normal (TODO standup)

    PLAN_ISSUED --> FOLLOW_UP: check date reached / check-in arrives / same-problem photo
    FOLLOW_UP --> PLAN_ISSUED: REPEAT, REMIND, or CONTINUE with Day 14 still to come
    FOLLOW_UP --> CLOSED: CONTINUE, last check-in
    FOLLOW_UP --> ESCALATED: SWITCH_OR_ESCALATE

    RETAKE --> SUPERSEDED: farmer says different problem
    ASKING --> SUPERSEDED: farmer says different problem
    CONFIRMED --> SUPERSEDED: farmer says different problem
    PLAN_ISSUED --> SUPERSEDED: farmer says different problem
    FOLLOW_UP --> SUPERSEDED: farmer says different problem

    RETAKE --> CLOSED: 7 days no activity
    ASKING --> CLOSED: 7 days no activity
    CONFIRMED --> CLOSED: 7 days no activity

    CLOSED --> [*]
    ESCALATED --> [*]
    SUPERSEDED --> [*]
```

Not drawn, to keep the picture readable: the farmer can press "Escalate" (`POST /health/escalate`)
in any waiting open state, which goes to `ESCALATED` (row T20 in section 3).

## 3. Transition table

"Saved" lists what is written in the same transaction. Every row **also** writes one
`case_events` row of type `transition` (section 6), so that is not repeated below.

| # | From | To | Trigger | Saved |
|---|---|---|---|---|
| T1 | (none) | `NEW` | API: `POST /health/diagnose` without `case_id`, field has no open case | `cases` row (`state = NEW`); each photo to MinIO + `case_images` (`kind = diagnosis`); event `photo` per photo |
| T2 | `NEW` | `GATED` | Gate: `gate.check()` passes for at least one photo | event `gate_result` per photo (`reason = null` + measurements) |
| T3 | `NEW` | `RETAKE` | Gate: every photo refused | event `gate_result` per photo (reason key, e.g. `gate.blurry`). API answers `next.type = retake` |
| T4 | `RETAKE` | `RETAKE` | API: `POST /health/diagnose` with `case_id`; gate refuses again | photos + `case_images` (`kind = retake`); events `photo`, `gate_result` |
| T5 | `RETAKE` | `GATED` | API: `POST /health/diagnose` with `case_id`; gate passes | photos + `case_images` (`kind = retake`); events `photo`, `gate_result` |
| T6 | `GATED` | `PREDICTED` | Engine step: CNN `predict()` on the photos that passed, then `engine.start(cnn, ctx, repo, cfg)` | `cases.top3`; event `prediction` (`probs`, `top3`, `energy`, `model_version`) |
| T7 | `PREDICTED` | `CONFIRMED` | Engine: `start()` returns `Confirm` (posterior >= `confirm_threshold` 0.85, zero questions) | `cases.diagnosis`, `posterior`, `engine_state`, `questions_asked = 0` |
| T8 | `PREDICTED` | `ASKING` | Engine: `start()` returns `Ask`, `state.mode = image` | `cases.posterior`, `engine_state`, `questions_asked = 1`; event `question` |
| T9 | `PREDICTED` | `ASKING` (symptom-only) | Engine: `start()` returns `Ask` with `state.mode = symptom_only`, because `cnn.ood` is true or max CNN prob < `ood_max_prob` (0.40) | as T8; event `question` payload has `mode = symptom_only` |
| T10 | `PREDICTED` | `ESCALATED` | Engine: `start()` returns `Escalate` (possible in symptom-only mode, or if C chooses `Escalate('ood')`) | `cases.posterior`, `engine_state`; `escalations` row (`packet`); event `escalation` |
| T11 | `ASKING` | `ASKING` | API: `POST /health/answer`; `engine.answer()` returns `Ask` | `cases.posterior`, `engine_state`, `questions_asked = len(state.asked)`; events `answer`, `question` |
| T12 | `ASKING` | `CONFIRMED` | API: `POST /health/answer`; engine returns `Confirm` | `cases.diagnosis`, `posterior`, `engine_state`; event `answer` |
| T13 | `ASKING` | `ESCALATED` | API: `POST /health/answer`; engine returns `Escalate` (3 questions used, or no useful question left) | `cases.posterior`, `engine_state`; `escalations` row; events `answer`, `escalation` |
| T14 | `CONFIRMED` | `PLAN_ISSUED` | API: `POST /health/plan/{case_id}` (diagnosis is not `normal`) | `cases.preference`, `days_to_harvest`; `plans` row (`plan`, `plan_schema_version`, `next_check_date`); event `plan` |
| T15 | `CONFIRMED` | `CLOSED` | Engine result: `Confirm('normal')`. Runs straight after T7 / T12 in the same request (**TODO standup**, section 8) | event `transition` only (reason `normal`) |
| T16 | `PLAN_ISSUED` | `FOLLOW_UP` | Daily job: today >= latest `plans.next_check_date`. **Or** API: `POST /health/followup` arrives first (farmer checks in early or the job has not run yet); then T16 and T17/T18 happen in one request. **Or** the farmer sends a new photo and answers "Yes, the same problem" (event `same_problem`, trigger `api:same_problem`, section 5) | nothing else |
| T17 | `FOLLOW_UP` | `PLAN_ISSUED` | API: `POST /health/followup`; `engine.followup()` action is `REPEAT` or `REMIND`, or `CONTINUE` when a Day-14 check is still to come | `followups` row (`day`, `answers`, `status`); new `plans` row with the same `plan` and a new `next_check_date` (plans are only inserted, never edited); events `followup`, `plan` |
| T18 | `FOLLOW_UP` | `CLOSED` | API: `POST /health/followup`; action `CONTINUE` and this was the last check-in (Day 7 if Day 14 is dropped, else Day 14) | `followups` row; event `followup` |
| T19 | `FOLLOW_UP` | `ESCALATED` | API: `POST /health/followup`; action `SWITCH_OR_ESCALATE` | `followups` row; `escalations` row; events `followup`, `escalation` |
| T20 | `RETAKE`, `ASKING`, `CONFIRMED`, `PLAN_ISSUED`, `FOLLOW_UP` | `ESCALATED` | API: `POST /health/escalate` (farmer presses "talk to an expert") | `escalations` row; event `escalation` (reason `farmer_request`) |
| T21 | `RETAKE`, `ASKING`, `CONFIRMED`, `PLAN_ISSUED`, `FOLLOW_UP` | `SUPERSEDED` | Farmer answered "No, a different problem" to "Is this the same problem?" (section 5; the API field is a pending contract change, 5.2) | event reason `different_problem`; then T1 for the new case; old case: `superseded_by = new case id`. All in one transaction |
| T22 | `RETAKE`, `ASKING`, `CONFIRMED` | `CLOSED` | Daily job: 7 days with no activity (section 7) | event `transition` only (reason `inactive_7_days`) |
| T23 | `PLAN_ISSUED`, `FOLLOW_UP` | `CLOSED` | Daily job: no check-in 7 days after the check date was due (section 7) | event `transition` only (reason `followup_missed`) |

Only if `/health/symptoms` comes into scope (DECISIONS.md #3 says out of scope for v1):
`NEW -> ASKING` through `engine.start_symptom_only()`, no photo, no gate, no CNN.
It skips `GATED` and `PREDICTED` because there is nothing to gate or predict.

### 3.1 Why `NEW`, `GATED`, `PREDICTED` are never seen by the app

T1 -> T2 -> T6 -> T7/T8/T9/T10 all run inside **one** `POST /health/diagnose` request and **one**
transaction. The gate and CNN take about 0.3 s, so this is fine. The app only ever sees the
state the request ends in: `RETAKE`, `ASKING`, `CONFIRMED`, `CLOSED` (normal) or `ESCALATED`.
We still write each passing state's `transition` event, so the history shows every step.

If anything fails half way (for example the engine raises), the whole transaction is rolled
back: no case row, no events. The field stays free and the farmer can simply send the photo
again. Photos already uploaded to MinIO stay there as orphans; that is acceptable for v1
(a cleanup job can remove objects that no `case_images` row points to).

### 3.2 Engine result -> state (one rule, used by T7-T13)

| Engine returns | New state | API `next.type` |
|---|---|---|
| `Ask` | `ASKING` | `question` |
| `Confirm` | `CONFIRMED` (then `CLOSED` if `disease_id == 'normal'`, TODO) | `diagnosis` (`confirmed: true`) |
| `Escalate` | `ESCALATED` | `escalation` |

The gateway stores `step.state.to_dict()` in `cases.engine_state` and `step.state.posterior`
in `cases.posterior`. It never reads inside `engine_state` except through
`EngineState.from_dict()` (the engine owns that format).

The engine gets the context on every call through engine_adapter (G45, ctx= design).

Engine errors (ENGINE.md §11): `CaseAlreadyDecided` and `QuestionAlreadyAnswered` -> 409;
`UnknownQuestion` and `InvalidOption` -> 422. With the state checks in section 4,
`CaseAlreadyDecided` should never happen (only `ASKING` cases reach `engine.answer()`), but we
still map it.

### 3.3 Two requests at the same time

A farmer may tap "answer" twice. Every request that changes a case first locks the case row
(`SELECT ... FROM cases WHERE id = :id FOR UPDATE`). The second request waits until the first
has finished, then sees the new state and gets a 409. Simple rule: **lock, check state,
change, write events, commit**.

## 4. Endpoints allowed per state

`GET /health/cases/{case_id}` is allowed in **every** state (it lets the app resume).
Any call not marked "yes" returns **HTTP 409** with the error from `openapi.yaml`
(`components/responses/Conflict`):

```json
{ "error_code": "CASE_WRONG_STATE", "message": { "key": "err.case_wrong_state", "params": { "state": "<current state>" } } }
```

(`err.case_wrong_state` exists in `message_keys.yaml`.)

| State | `diagnose` with `case_id` (retake) | `answer` | `plan` POST | `plan` GET | `followup` | `escalate` | `next` in `GET /health/cases` |
|---|---|---|---|---|---|---|---|
| `NEW`, `GATED`, `PREDICTED` | - | - | - | - | - | - | never seen (section 3.1) |
| `RETAKE` | **yes** | - | - | - | - | **yes** | `retake` step (reason from the last `gate_result` event) |
| `ASKING` | - | **yes** | - | - | - | **yes** | the pending `question` (last id in `engine_state.asked`) |
| `CONFIRMED` | - | - | **yes** | - | - | **yes** | `diagnosis` |
| `PLAN_ISSUED` | - | - | - | **yes** | **yes** (early check-in) | **yes** | `null` |
| `FOLLOW_UP` | - | - | - | **yes** | **yes** | **yes** | `null` (app shows the check-in screen from `state`) |
| `CLOSED` | - | - | - | yes, if a plan exists | - | - | `null` |
| `ESCALATED` | - | - | - | yes, if a plan exists | - | - (already escalated) | `escalation` |
| `SUPERSEDED` | - | - | - | yes, if a plan exists | - | - | `null` |

Calls that do not need an existing case:

- `POST /health/diagnose` **without** `case_id`: allowed if the field has no open case. If it has
  one, see section 5.
- `POST /health/symptoms`: same rule (if it is in scope at all).

Other 409s that are not "wrong state" (they keep their own codes):

- `GET /health/plan/{id}` when no plan was ever issued: 409 (as `openapi.yaml` says).
- `POST /health/followup` for a `day` already submitted: 409 (`UNIQUE (case_id, day)` in `followups`).
- `POST /health/answer` for a question already answered: 409 from the engine (`QuestionAlreadyAnswered`).
  `message_keys.yaml` has `err.case.question_already_answered` for it; `openapi.yaml` has no
  matching `error_code` yet (proposal: `QUESTION_ALREADY_ANSWERED`, section 5.3).

## 5. One open case per field

The database refuses a second open case on the same field (partial unique index
`uq_cases_one_open_per_field`). So when the farmer sends a new photo for a field that already
has an open case, we must ask: **"Is this the same problem?"**

Code: `backend/app/cases/service.py`, tests: `backend/tests/test_case_service.py`.

### 5.1 Flow (final, Day 9)

```mermaid
flowchart TD
    P[Photo for field, no case_id] --> S{start_case: open case on field?}
    S -- no --> N[create NEW case, T1<br/>outcome: created]
    S -- yes --> Q[create nothing<br/>outcome: needs_confirmation + existing case_id]
    Q --> A{Farmer: same problem?}
    A -- yes --> R{confirm_case same_problem = true}
    R -- PLAN_ISSUED --> F[transition same_problem: FOLLOW_UP<br/>outcome: resumed]
    R -- ASKING / other open state --> K[state unchanged<br/>outcome: resumed]
    A -- no --> D[confirm_case same_problem = false, ONE transaction:<br/>1. old: transition superseded -> SUPERSEDED<br/>2. create NEW case, T1<br/>3. old.superseded_by = new.id<br/>outcome: created]
```

1. **`start_case(session, field_id)`** (photo arrives without `case_id`):
   - no open case on the field -> create a `NEW` case (T1). Outcome `created`.
   - an open case exists -> **create nothing**. Outcome `needs_confirmation` with the existing
     case. The API turns this into the "Is this the same problem?" question (5.2).
   - "Open" = any state except `CLOSED`, `ESCALATED`, `SUPERSEDED`
     (`CLOSED_CASE_STATES` in `app/db/models.py`). A field whose last case is closed,
     escalated or superseded just gets a new case, with no question.
2. **`confirm_case(session, field_id, existing_case_id, same_problem)`**:
   first locks the existing case (`SELECT ... FOR UPDATE`) and checks it is still open and
   belongs to this field; else `CaseNotOpen` (-> 409 `CASE_WRONG_STATE`), or `CaseNotFound`
   (-> 404).
   - **Yes, same problem** -> resume that case. Outcome `resumed`.
     - `PLAN_ISSUED` -> `FOLLOW_UP` (the new photo counts as a check-in; T16, event
       `same_problem`, trigger `api:same_problem`).
     - `ASKING` stays `ASKING` (the pending question is in `engine_state`); `RETAKE`,
       `CONFIRMED`, `FOLLOW_UP` also stay. No state change, so no `transition` event.
     - The new photo is not used yet. (Later: attach it as a follow-up photo.)
   - **No, a different problem** -> in **one transaction** (a savepoint; the request commits once):
     1. old case -> `SUPERSEDED` through `transition()` (T21, reason `different_problem`),
        which writes its `case_events` row; now the field has no open case;
     2. create the new case (T1);
     3. set `old.superseded_by = new.id`.

     If any step fails, nothing is saved: the old case keeps its state. The order is forced:
     the new row cannot exist while the old one is open (unique index), and `superseded_by`
     can only point at a row that exists (foreign key). Outcome `created`.
     `NEW` / `GATED` / `PREDICTED` cannot be superseded (they never wait, section 3.1).
3. Every state change goes through `transition()`; nothing in `service.py` commits.

### 5.1.1 Two starts at the same moment

Two requests for the same field may both see "no open case" and both insert. The unique
index lets the first insert through and makes the second **wait** until the first commits;
then the second insert fails with `IntegrityError` on `uq_cases_one_open_per_field`.
`start_case` runs the insert in a savepoint, catches **only that** error (any other
`IntegrityError`, e.g. unknown field, is re-raised), reads the field's open case again and
returns it as `needs_confirmation`. Result: exactly one open case, no crash.

Two "No, different problem" answers for the same case: the second waits for the row lock,
then sees `SUPERSEDED` and gets `CaseNotOpen` (409).

### 5.2 Which field carries the farmer's answer

`openapi.yaml` has **no** field for it today (checked Day 9), so the HTTP side is not wired
yet. Smallest proposed contract change (A to open as a separate PR, D must agree), CC1 + CC2
below:

- `DiagnoseRequest`: two optional form fields, sent together, only after a 409
  `OPEN_CASE_EXISTS`: `existing_case_id` (uuid) and `same_problem` (boolean). Not allowed
  with `case_id` (400). Sending only one of the two is 400.
- `/health/diagnose` 409 example `OPEN_CASE_EXISTS` with `params: { case_id, state }`.

### 5.2.1 Known limitation: the photo is uploaded twice

After a 409 `OPEN_CASE_EXISTS` the server keeps nothing (the photos are not stored). When the
farmer answers, the app **re-uploads the same photo(s)** with `existing_case_id` +
`same_problem`. On a slow rural connection that is a second upload of up to 3 x 5 MB.
Accepted for v1 because it keeps the server stateless between the two calls.

Possible later fix: on the first call, store the upload server-side (MinIO, with a short
expiry) and return an `upload_id` in the 409; the app then answers with `upload_id` instead of
the photos. That is another contract change and needs a cleanup job for unused uploads.

### 5.3 Contract changes to propose (`openapi.yaml` is read-only for this task)

| # | Change | Why |
|---|---|---|
| CC1 | `DiagnoseRequest.existing_case_id` (optional uuid) + `same_problem` (optional boolean), sent together; not allowed with `case_id` (400). Replaces the Day-7 idea `supersedes_case_id`, because "Yes" now also changes state (`PLAN_ISSUED -> FOLLOW_UP`) | Carries the farmer's answer to "Is this the same problem?" |
| CC2 | `/health/diagnose` 409 example `OPEN_CASE_EXISTS` with `params: { case_id, state }` | The app needs the old case id to ask the question and to resume it (DAY0 review H6: "the 409 error does not return the open case_id") |
| CC3 | Message key for "Is this the same problem?" plus Yes / No labels (D's catalogue) | No key exists today |
| CC4 | `error_code` values for the engine's 409s: `QUESTION_ALREADY_ANSWERED`, `CASE_ALREADY_DECIDED` (keys already in `message_keys.yaml`) | `openapi.yaml` lists only `CASE_WRONG_STATE` |
| CC5 | Document that `POST /health/followup` and `POST /health/escalate` return 409 `CASE_WRONG_STATE` in the states of section 4 | Today only the generic Conflict response is listed |
| CC6 | Depends on the "not sure" decision (section 8): if "not sure" does **not** count, `Question.question_number` (max 3) and `cases.questions_asked` (CHECK 0-3) no longer fit "questions shown" | Avoids a schema/API mismatch |

## 6. Every transition writes a `case_events` row

`case_events` is append-only (a trigger blocks UPDATE). Rule: **each transition writes exactly
one `type = 'transition'` row**, in the same transaction as the state change, including
same-state transitions such as `ASKING -> ASKING` and `RETAKE -> RETAKE`. The content events
(`photo`, `answer`, ...) are written next to it.

`transition` payload:

```json
{ "from": "ASKING", "to": "CONFIRMED", "trigger": "api:answer", "reason": null }
```

- `from` is `null` for T1.
- `trigger` is one of `api:diagnose`, `api:retake`, `api:answer`, `api:plan`, `api:followup`,
  `api:same_problem`, `api:escalate`, `api:supersede`, `gate`, `engine`, `job:followup_due`,
  `job:auto_close`.
- `reason` is a short id when it helps: `normal`, `low_confidence`, `no_separating_question`,
  `ood`, `farmer_request`, `inactive_7_days`, `followup_missed`, `different_problem`
  (supersede; the new case id is in `cases.superseded_by`, because the new case does not
  exist yet when this event is written).

Content events (proposed payloads; type names are the `case_event_type` enum):

| Type | Payload |
|---|---|
| `photo` | `{ image_id, kind, sha256 }` |
| `gate_result` | `{ image_id, reason, blur, mean, dark_share, bright_share }` (`reason` null = passed) |
| `prediction` | `{ top3, probs, energy, model_version, temperature }` |
| `question` | `{ question_id, question_number, mode }` |
| `answer` | `{ question_id, option_id }` |
| `plan` | `{ plan_id, next_check_date }` |
| `followup` | `{ followup_id, day, status, action }` |
| `escalation` | `{ escalation_id, reason }` |

With this log, `GET /health/cases/{id}` and any later audit can rebuild what happened.

## 7. Abandoned cases

- **`ASKING` stays resumable.** The pending question is stored in `cases.engine_state`
  (last entry of `asked`), so the app can call `GET /health/cases/{id}` days later and show it
  again. No time limit inside the engine.
- **Proposal: auto-close after 7 days of no activity.** A daily job (the same one that sets
  `FOLLOW_UP`, T16):
  - `RETAKE`, `ASKING`, `CONFIRMED` with no new `case_events` row for 7 days -> `CLOSED`,
    reason `inactive_7_days` (T22).
  - `PLAN_ISSUED`, `FOLLOW_UP` with no check-in 7 days after the check date was due -> `CLOSED`,
    reason `followup_missed` (T23).
  - "Last activity" = newest `case_events.ts` of the case, not `cases.updated_at`
    (`updated_at` only changes when the case row itself changes).
- Why close instead of keep open: an old open case blocks the field (one-open-case rule), so
  the farmer would get the "same problem?" question for a problem from weeks ago.
- 7 days is a placeholder in config (`auto_close_days`), not in code.
- A farmer who comes back after auto-close sees `state: CLOSED` and starts a new case.

## 8. Decisions from today's standup

- **Does "not sure" count toward the 3 questions?**
  TODO(standup 2026-12-17): decision not given yet.
  Note for the decision: B's keys say every question has a `not_sure` option
  (`message_keys_b.yaml`), so to the API it is a normal `option_id`. If it counts, nothing
  changes. If it does not, see CC6 (`questions_asked` CHECK 0-3 and `question_number` max 3).
  The counting itself is in the engine (`max_questions`), so this is mostly C's change.
- **Does `normal` go `CONFIRMED -> CLOSED` with no plan?**
  TODO(standup 2026-12-17): decision not given yet.
  This doc assumes **yes** (T15), as ENGINE.md §8 says "`Confirm('normal')` means A issues no
  treatment plan" and `POST /health/plan` already returns 409 for `normal`. If the answer is
  no, `normal` cases would stay `CONFIRMED` until auto-close (T22) and block the field.
- Already open in DECISIONS.md and affecting T17/T18: Day 7 only, or Day 7 + 14
  (DECISIONS.md #1). The design works for both; a config value `followup_days` (`[7]` or
  `[7, 14]`) decides what "last check-in" means.

## 9. Questions for C

1. **"Not sure"**: is `not_sure` an option in `repo.options(q)`, with likelihood rows or a
   uniform likelihood? Does it count toward `max_questions` (section 8)?
2. **OOD photos**: the gate has no rice-or-not threshold yet, so A will send
   `CnnOutput.ood = False` until an energy threshold exists. OK? And for an OOD photo:
   symptom-only questions (T9) or `Escalate('ood')` straight away (T10)? (ENGINE.md §12 #6.)
3. **`start()` returning `Escalate`**: confirm it can happen (for example symptom-only mode
   with no useful question), so A must support `PREDICTED -> ESCALATED` (T10).
4. **Several photos**: up to 3 photos per request. How should A combine the CNN outputs into
   one `CnnOutput` (average the `probs`? take the most confident?), or should only one photo
   go to the engine?
5. **Follow-up actions**: for `REPEAT` and `REMIND`, how many days until the next check
   (`next_check_date`)? After `CONTINUE` on Day 7, is a Day-14 check still wanted?
6. **Resume after an engine upgrade**: if a case waits in `ASKING` and the engine version
   changes, can the new engine read the old `engine_state` (`from_dict`)? If not, A should
   restart or close such cases.
7. **Escalate with a best guess**: `Diagnosis.confirmed = false` means "best guess only".
   Should A show the top posterior disease with an escalation, or only the escalation?

## 10. Questions for D

1. **"Is this the same problem?"** screen: OK to drive it from the 409 `OPEN_CASE_EXISTS`
   with `params.case_id` (CC2), and to answer by re-sending the photo with
   `existing_case_id` + `same_problem` (CC1)? Who adds the message keys (CC3)?
2. **Resume**: when the app opens, does it know the open case id (stored on the phone), or
   does it need a "get the open case for this field" endpoint?
3. **`normal` result**: which screen ends the flow when the case goes straight to `CLOSED`
   (no plan button)?
4. **"Talk to an expert" button**: in which states should it show? This doc allows
   `POST /health/escalate` in `RETAKE`, `ASKING`, `CONFIRMED`, `PLAN_ISSUED`, `FOLLOW_UP` (T20).
5. **Early check-in**: may the farmer send the follow-up before the check date
   (allowed here in `PLAN_ISSUED`)?
6. **Auto-closed cases**: what should the app show when `GET /health/cases/{id}` returns
   `CLOSED` for a case the farmer left (for example "This check was closed. Start a new one.")?
7. **409 errors**: is one generic `err.case_wrong_state` enough, or do you want a specific key
   per case (`err.case.already_decided`, `err.case.question_already_answered`, CC4)?
