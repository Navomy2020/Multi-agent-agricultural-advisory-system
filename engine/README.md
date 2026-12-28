# engine/

**Owner: Member C, diagnosis engine.** The one engine is `engine/engine.py` (`KrishimitraEngine`).
It follows `docs/contracts/engine_interface.py` and `docs/contracts/ENGINE.md`.
`docs/contracts/stub_engine.py` is only the old placeholder.

## For A: using the engine

One import line:

```python
from engine.engine import KrishimitraEngine
```

(Run from the repo root, or have it on `sys.path`. If the backend has already loaded
`app.engine_contract`, the contract classes are the same objects, so `isinstance` checks work.)

The engine is pure and keeps nothing between calls. Everything it remembers is in
`EngineState`, which you store (as JSON) with the case. Every call returns a **new** state.

```python
from datetime import date
from engine.engine import KrishimitraEngine           # first: this also makes `engine_interface` importable
from engine_interface import Ask, Confirm, Context, CnnOutput, EngineConfig, EngineState, Escalate

eng, cfg = KrishimitraEngine(), EngineConfig()
ctx = Context(sowing_date=date(2026, 6, 1), season="virippu", variety=None, today=date.today())
# repo = your KnowledgeRepo (database version). Tests use engine.knowledge.InMemoryKnowledgeRepo.

# 1. Start. probs = Classifier.predict(...).probs: already temperature-scaled, do NOT apply T again.
step = eng.start(CnnOutput(probs=result.probs, ood=False), ctx, repo, cfg)
#    No photo, or the gate said it is not a rice leaf:  eng.start_symptom_only(ctx, repo, cfg)

# 2. Save the state after EVERY step.
state_json = step.state.to_json()            # a string; store it in the JSONB column

# 3. Later, when the farmer answers the question you showed:
state = EngineState.from_json(state_json)
step = eng.answer(state, question_id, option_id, repo, cfg, ctx=ctx)   # pass ctx every time
state_json = step.state.to_json()

# 4. Branch on the result.
if isinstance(step, Ask):        ...   # show step.question_id, number step.question_number
elif isinstance(step, Confirm):  ...   # step.disease_id, step.posterior
elif isinstance(step, Escalate): ...   # step.reason
```

Always pass `ctx=ctx` to `answer()`. It is an addition to the contract: without it the crop-stage filter
(G45) is not applied from the second question on.

### What each NextStep means for the case

| NextStep | What it means | `state.status` | What A does with the case |
|---|---|---|---|
| `Ask(question_id, question_number, state)` | The engine needs one more answer. `question_number` counts from 1. | `open` | Show that question with its options (and "not sure"). Wait for the answer, then call `answer()`. Keep the case open. |
| `Confirm(disease_id, posterior, state)` | Done: top probability is at least `confirm_threshold` (see "Thresholds"). This can happen with **zero** questions. `disease_id == "normal"` means no treatment plan. | `confirmed` | Close the diagnosis; build the treatment plan unless `normal`. No more `answer()` calls. |
| `Escalate(reason, state)` | The engine will not decide. It is **not** a diagnosis. Do not show a disease name. | `escalated` | Send the case to the KVK path. `low_confidence` = 3 questions asked, still below `confirm_threshold`; `no_separating_question` = no question left that tells the likely diseases apart; `ood` is in the contract but the engine currently handles an unusable photo by switching to symptom-only. |

Once the status is `confirmed` or `escalated`, `answer()` raises `CaseAlreadyDecided`.

### Thresholds (v1.1)

| Setting | Recommended | Note |
|---|---|---|
| `confirm_threshold` | 0.97 | **PROVISIONAL**: the team has not finalised it. If it becomes 0.95, only this value changes. |
| `max_questions` | 3 | |
| `min_info_gain_bits` | 0.02 | |
| `ood_max_prob` | 0.40 | |

- **The live app reads `backend/app/engine_config.yaml`** (A's file). It uses 0.85 until A changes it. `EngineConfig()` with no
  arguments also gives 0.85, so always pass the config.
- The recommended values are kept in `engine/config/recommended_thresholds.yaml`, which only the simulation reads.
  To try another threshold, change it there and run `python -m engine.sim.v1_1`.
- The two C5 options in `engine/config/engine.yaml` (`confirm_threshold_by_class`, `ask_first_pairs`) stay **off**.

### Errors from `answer()`

`CaseAlreadyDecided` (case is over), `QuestionAlreadyAnswered`, `UnknownQuestion` (not the question
last asked), `InvalidOption`. `SowingDateTooOld` is raised if the crop is more than 200 days after sowing.
A malformed `CnnOutput.probs` (wrong keys, not summing to 1) raises `ValueError`.

### Other notes

- **Questions counted:** a "not sure" answer counts toward the 3-question limit (`engine/config/engine.yaml`).
  It never changes the belief.
- **Photo, then symptoms:** with `ood=True` the engine ignores the CNN and starts from the context prior.
- **Follow-up:** `eng.followup(FollowupInput(...), cfg)` returns a `status` and an `action` from the rules table in
  `engine/followup.py` (reasons: `engine/docs/followup_rules.md`). Build the farmer's next step from `action`, never from
  `status`: `STABLE` can come with `REPEAT` or `SWITCH_OR_ESCALATE`. A day other than 7 or 14, or a percent that is not a
  whole number from 0 to 100, raises `ValueError`.
- **Follow-up threshold:** `EngineConfig.followup_worsening_pct`, default 50 (project rule, not POP), set in
  `docs/contracts/engine_interface.py`. `load_config()` in `backend/app/engine_adapter.py` does not accept this key, so
  the app's config always holds the default.
- **Version:** new states say `krishimitra-engine-1.1` in `step.state.engine_version` (it is inside the state already). States saved
  by the older engine (`krishimitra-engine-0.2`) still load and continue; they keep their old label.
- Results of the simulation: `engine/reports/simulation_v1.md`; v1.0 vs v1.1: the last section of `engine/reports/c5_report.md`.
