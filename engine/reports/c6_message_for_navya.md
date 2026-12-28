# Message for Navya (A): follow-up rules (C6)

Hi Navya, the follow-up rules are now in the real engine. They are on my branch `feat/engine-c6-followup`, not committed or merged yet; I will tell you when the PR is open.

**What changed**
- `KrishimitraEngine.followup(inp, cfg)` now uses my own rules table instead of the stub's. The method signatures did not change, and nothing in `docs/contracts` changed.
- **`/health/followup` still returns a fixed example and does not call the engine** (`submit_followup()` in `backend/app/api/stub.py`). You need to wire it to the engine; until then farmers do not get real follow-up results.

**When you wire it**
1. **Build `next_action` from the engine's `action`, never from `status`.** `STABLE` can come with `REPEAT` or with `SWITCH_OR_ESCALATE`.
2. Send `status` in lower case (`STABLE` -> `stable`), as in `DECISIONS.md`.
3. The engine raises `ValueError` if the day is not 7 or 14, or the percent is not a whole number from 0 to 100. `50.0` is also refused, so pass an `int`.

**Please check the key names.** They do not agree today:
- `message_keys.yaml` and the mock use `fu.action.continue`, `fu.action.repeat`, `fu.action.switch_or_escalate`, `fu.action.remind`.
- The `openapi.yaml` examples use `followup.continue_plan` and `followup.escalate_to_kvk`, which are not in the catalogue.
- The mock (`client/mock/server.mjs`) also picks one action per status and ignores the percent, so it cannot show `stable` with `switch_or_escalate`.

**The 50% threshold** is `EngineConfig.followup_worsening_pct`: a project rule, not POP. Your `load_config()` does not accept this key, so the app will use the default 50. Please do not add it to `engine_config.yaml` before `load_config()` allows it, or the server will not start.

**I need your OK on two things**
1. Treated, nothing new, not spreading, but 50% or more of the hills affected: the engine now says `STABLE` + `SWITCH_OR_ESCALATE`. The draft in ENGINE.md section 10 says `WORSENING` with the same action. OK?
2. If yes, please apply the new section 10 text. The diff is in `engine/docs/ENGINE_section10_proposal.md`.

Thanks!
