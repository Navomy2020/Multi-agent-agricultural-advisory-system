# Proposed text for ENGINE.md section 10 (for A)

`docs/contracts/ENGINE.md` was **not** edited; I may not change it. The diff below brings section 10 in line with `engine/followup.py`. Reasons: `engine/docs/followup_rules.md`.

**What changes in behaviour:** only the case "treated, not spreading, no new lesions, % at or above 50" (row 4). The draft gives `WORSENING`; the engine now gives `STABLE`. The action is the same, `SWITCH_OR_ESCALATE`. A percent that is not a whole number now raises `ValueError` too.

To apply: save the diff as `section10.diff`, then run `git apply section10.diff` from the repo root.

```diff
diff --git a/docs/contracts/ENGINE.md b/docs/contracts/ENGINE.md
--- a/docs/contracts/ENGINE.md
+++ b/docs/contracts/ENGINE.md
@@ -135,19 +135,25 @@ Example, question "lesion shape", disease X: diamond = often (0.6), oval = somet
 
 A missing (disease, question) row means "no information": the repo returns `1 / n_options`.
 
-## 10. Follow-up rules (C6 draft table)
+## 10. Follow-up rules (C6)
 
-`followup(inp, cfg)` is a pure function. Placeholder table, first matching row wins:
+`followup(inp, cfg)` is a pure function. Rows are checked top to bottom, first match wins. `HIGH` = `cfg.followup_worsening_pct`, default 50 (project rule, not POP):
 
 | # | Condition | Status | Action |
 |---|---|---|---|
 | 1 | `treatment_applied` is false | `NOT_TREATED` | `REMIND` |
-| 2 | `patch_spreading` or `pct_hills_affected ≥ followup_worsening_pct` | `WORSENING` | `SWITCH_OR_ESCALATE` |
-| 3 | `new_lesions_on_new_leaves`, day 7 | `STABLE` | `REPEAT` |
-| 4 | `new_lesions_on_new_leaves`, day 14 | `STABLE` | `SWITCH_OR_ESCALATE` |
-| 5 | otherwise | `IMPROVING` | `CONTINUE` |
+| 2 | `patch_spreading` | `WORSENING` | `SWITCH_OR_ESCALATE` |
+| 3 | `new_lesions_on_new_leaves`, `pct_hills_affected ≥ HIGH` | `WORSENING` | `SWITCH_OR_ESCALATE` |
+| 4 | no `new_lesions_on_new_leaves`, `pct_hills_affected ≥ HIGH` | `STABLE` | `SWITCH_OR_ESCALATE` |
+| 5 | `new_lesions_on_new_leaves`, `pct_hills_affected < HIGH`, day 14 | `STABLE` | `SWITCH_OR_ESCALATE` |
+| 6 | `new_lesions_on_new_leaves`, `pct_hills_affected < HIGH`, day 7 | `STABLE` | `REPEAT` |
+| 7 | otherwise | `IMPROVING` | `CONTINUE` |
 
-Limits of this table, for the meeting: the input has **no baseline** (the % hills at diagnosis), so `pct_hills_affected` can only be compared with an absolute cutoff; and the original C6 also took a new-growth CNN disease-vs-normal probability, which this input does not carry. The MVP plan lists Day-7 only; Day 14 is in the type but may be deferred.
+**The action decides the next step, not the status:** `STABLE` can come with `REPEAT` or `SWITCH_OR_ESCALATE`.
+
+`ValueError`: `day` is not 7 or 14, or `pct_hills_affected` is not a whole number from 0 to 100.
+
+Limits of this table: the input has **no baseline** (the % hills at diagnosis), so `pct_hills_affected` can only be compared with an absolute cutoff; and the original C6 also took a new-growth CNN disease-vs-normal probability, which this input does not carry. The MVP plan lists Day-7 only; Day 14 is in the type but may be deferred.
 
 ## 11. Errors → HTTP (for A)
 
```

## Other outdated lines in docs/contracts (not in the diff)

- `ENGINE.md` section 1, row `followup_worsening_pct`: it says "Placeholder for the follow-up table (§8)". The table is in section 10, and 50 is a project rule, not POP.
- `engine_interface.py`, comment above `followup_worsening_pct`: "the status is WORSENING" is no longer always true (row 4). Only the comment is outdated, not the code.
- `test_engine_contract.py`, comment above `ENGINES`: "Its followup() is still the stub's rules until C6" is outdated.
- `stub_engine.py` still has the old draft table, so the stub and the engine differ in row 4.
