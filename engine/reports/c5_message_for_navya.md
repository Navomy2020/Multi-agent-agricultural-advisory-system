# Message for Navya (A): engine thresholds, task C5

Hi Navya, here are the values for `backend/app/engine_config.yaml`. They **replace my Day 11 message** (`message_for_navya.md`), which said 0.95.

```yaml
confirm_threshold: 0.97      # now 0.85 in your file
max_questions: 3             # unchanged
min_info_gain_bits: 0.02     # unchanged
ood_max_prob: 0.40           # unchanged
```

**What changes for the app** (hold-out photos, simulated farmer who makes mistakes, 0.85 -> 0.97):

- Confirmed answers that are right: clean 98.8% (14770 of 14955) -> 99.5% (14386 of 14455); hard photos 98.5% (18517 of 18799) -> 99.3% (17580 of 17708).
- Cases sent to an expert: clean 1.0% (145 of 15100) -> 4.3% (645 of 15100); hard photos 2.0% (381 of 19180) -> 7.7% (1472 of 19180). Please make sure the Escalate screen and the KVK side can take this.
- Questions per case: clean 0.06 -> 0.25; hard 0.14 -> 0.45.

**If that is too many expert cases, use 0.95.** It gives 99.4% (14606 of 14696) right and 2.7% (404 of 15100) escalated on clean, 99.2% (18038 of 18190) and 5.2% (990 of 19180) on hard. Please agree this with the team before you merge.

I checked your code (read only): the thresholds are not hard-coded, `engine_adapter.py` reads them from the yaml file. The file still says 0.85, so the change is that one line, plus its comment that calls the values "C's current defaults".

Please do not apply the temperature T anywhere else; the server already applies it once. I also added two options in `engine/config/engine.yaml`. Both are off, so your side behaves exactly as before; please leave them off.

These numbers use dataset photos, script-damaged copies and simulated answers, not real farmers' photos. We must check again with real ones.
