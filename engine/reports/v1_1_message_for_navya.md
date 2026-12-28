# Message for Navya (A): engine v1.1

Hi Navya, engine v1.1 is ready on my branch `feat/engine-v1-1` (not merged yet).

**What changed**
- New cases now store `engine_version = "krishimitra-engine-1.1"` (before: `krishimitra-engine-0.2`).
- The decision rules are the same. What I recommend changing is one threshold, and it is in your file.

**Please put these values in `backend/app/engine_config.yaml`:**

```yaml
confirm_threshold: 0.97      # PROVISIONAL, the team has not finalised it; now 0.85 in your file
max_questions: 3             # unchanged
min_info_gain_bits: 0.02     # unchanged
ood_max_prob: 0.40           # unchanged
```

If the team picks 0.95, only `confirm_threshold` changes. **Until you edit this file, the app keeps using 0.85**, even with v1.1. Its comment "C's current defaults" also needs an update.

**What it does** (0.85 -> 0.97, simulated farmer who makes some mistakes):
- Confirmed answers that are right: clean photos 98.76% (14770 of 14955) -> 99.52% (14386 of 14455); damaged photos 98.50% (18517 of 18799) -> 99.28% (17580 of 17708).
- Cases sent to an expert: clean 0.96% (145 of 15100) -> 4.27% (645 of 15100); damaged 1.99% (381 of 19180) -> 7.67% (1472 of 19180).
- Average questions: clean 0.06 -> 0.25; damaged 0.14 -> 0.45.
- Wrong answers confirmed with no question: clean 7 of 755 photos -> 2 of 755; damaged 7 of 959 copies -> 4 of 959.

These are dataset photos, script-damaged copies and simulated answers, not real farmers' photos.

**Did the API change? No.** The engine's methods, the state fields and the errors are the same, and nothing in `docs/contracts` changed. Keep passing `ctx=ctx` to `answer()`, as you do now.

**Old cases still work.** A saved 0.2 case loads and continues in v1.1. It keeps its old version label, so you do not need to restart or migrate open cases.

**Please don't:** apply the temperature T again (your server already does it once), or turn on the two options in `engine/config/engine.yaml`. Both stay off.

**Next: follow-up rules.** The design is in `engine/docs/followup_rules.md`; the code is not written yet. I need your answer on two points:
1. `/health/followup` should build `next_action` from the engine's action, not from the status. A `stable` crop can also be sent to an expert.
2. For many affected hills with nothing new and no spreading, I propose `STABLE` + `SWITCH_OR_ESCALATE`. The draft in ENGINE.md section 10 says `WORSENING`. OK for you?
