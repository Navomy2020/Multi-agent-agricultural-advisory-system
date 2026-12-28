# C6 follow-up rules (member C, engine)

**Status: implemented** in `engine/followup.py` (called by `KrishimitraEngine.followup()`), tests in `engine/tests/test_followup.py`. `docs/contracts/ENGINE.md` section 10 still shows the older draft; the proposed new text is in `engine/docs/ENGINE_section10_proposal.md` and needs A's agreement.

## Inputs and outputs (`docs/contracts/engine_interface.py`)

| Input (`FollowupInput`) | Type | Farmer's question in the app |
|---|---|---|
| `day` | 7 or 14 | none; the app sends it (today always 7) |
| `treatment_applied` | yes / no | "Did you apply the recommended treatment?" |
| `new_lesions_on_new_leaves` | yes / no | "Do you see new spots on new leaves?" |
| `patch_spreading` | yes / no | "Is the affected patch spreading?" |
| `pct_hills_affected` | whole number 0 to 100 | "How many of your rice hills are affected?" (four pictures) |

- **Status** (`FollowupStatus`): IMPROVING, STABLE, WORSENING, NOT_TREATED.
- **Action** (`FollowupAction`): CONTINUE, REPEAT, SWITCH_OR_ESCALATE, REMIND.
- A day other than 7 or 14, or a percent outside 0 to 100, raises `ValueError`. So does a percent that is not a whole number (the stub does not check this).

**What the input does not tell us:** the % of hills at diagnosis. The engine can compare the % only with a fixed number, never with "before". The optional check-in photo is not an engine input either.

**Can any status go with any action? Yes.** `FollowupResult` holds two independent fields, and no rule in `docs/contracts/`, the engine, the database schema or the state machine ties them. The contract's own draft already pairs STABLE with SWITCH_OR_ESCALATE (ENGINE.md section 10, row 4). The state machine uses the action, not the status, to move the case.

## Rules: top to bottom, first match wins

`HIGH` = `EngineConfig.followup_worsening_pct` = **50 (project rule, not POP)**. "At or above" includes 50 itself. The caller passes the config; the default is in `docs/contracts/engine_interface.py`.

| # | Condition | Status | Action |
|---|---|---|---|
| 1 | `treatment_applied` is no | NOT_TREATED | REMIND |
| 2 | `patch_spreading` is yes | WORSENING | SWITCH_OR_ESCALATE |
| 3 | new lesions, and % at or above HIGH | WORSENING | SWITCH_OR_ESCALATE |
| 4 | no new lesions, and % at or above HIGH | STABLE | SWITCH_OR_ESCALATE |
| 5 | new lesions, % below HIGH, day 14 | STABLE | SWITCH_OR_ESCALATE |
| 6 | new lesions, % below HIGH, day 7 | STABLE | REPEAT |
| 7 | everything else: no new lesions, not spreading, % below HIGH | IMPROVING | CONTINUE |

**Change from the contract draft:** only row 4. The draft gives WORSENING for any % at or above 50; here that needs new lesions or spreading. The action is the same, so the farmer is sent to the same place with a truer message.

**Is there a source for 50?** No. I searched the text of the five PDFs in `sources/` and found no % of hills for judging a crop after treatment. The nearest is KAU POP 2016 (`sources/pop2016.pdf`), Table 8, printed page 27 (PDF page 35). It says when to *start* control, in other units: for example sheath blight "10% or more affected tillers", blast "5 to 10% leaf area damaged", tungro "1 affected hill/ m2". These cannot be turned into a % of hills at a check-in.

One threshold is used on purpose: the app sends only four values, and a second made-up number would add nothing we can check.

## The four difficult cases

**a) New lesions, not spreading, low %: STABLE.** Day 7: REPEAT. Day 14: SWITCH_OR_ESCALATE.
- Why: new spots mean the disease is still active, so this is not IMPROVING. But few hills are affected and the patch is not growing, so "Disease is spreading" (the app's text for WORSENING) would be untrue.
- Safer for the farmer: WORSENING, as the mock does, because an expert sees the case a week earlier. The cost is many expert calls for small problems. The day-14 rule limits the risk to one more week.

**b) No new lesions, not spreading, but very high % (for example 90): never IMPROVING. STABLE / SWITCH_OR_ESCALATE.**
- Why not IMPROVING: with most hills affected, "continue normal field care" could hide a serious loss. The answers may also contradict each other, or be a mistake.
- Why not WORSENING: nothing spread, so we must not tell the farmer it did. No contract rule forces WORSENING here.
- Why not REPEAT: old spots may stay on the leaves after the treatment worked, so a second spray could be wasted. An expert should look first.
- Safer for the farmer: escalating. The cost is an unneeded call when the treatment did work. The day-0 % would settle many of these cases.
- The rule starts at HIGH (50: project rule, not POP), so the app's "many" (60) is treated like "most" (90).

**c) Still STABLE on day 14: SWITCH_OR_ESCALATE, never REPEAT.**
- Why: the farmer has had two weeks and new spots still appear. Repeating the same treatment again wastes time and money.
- Safer for the farmer: escalating.
- All other rows give the same result on day 7 and day 14.

**d) Not treated, with any other answers: NOT_TREATED / REMIND.**
- Why: the other answers cannot show that the treatment failed, because it was not used. "Switch" makes no sense yet.
- Safer for the farmer: escalating when the patch is also spreading or the % is high, because a reminder alone can lose a week. The contract has one action per result, so I keep REMIND and ask the team (question 2 below).

## What the app sends

From `client/src/utils/hills.ts` (proposed by D):

| Picture | Sends | Against HIGH = 50 (project rule, not POP) | Result if nothing is new or spreading |
|---|---|---|---|
| few | 10 | below | IMPROVING / CONTINUE |
| some | 30 | below | IMPROVING / CONTINUE |
| many | 60 | at or above | STABLE / SWITCH_OR_ESCALATE |
| most | 90 | at or above | STABLE / SWITCH_OR_ESCALATE |

- **The values fit.** HIGH falls between "some" and "many". Any HIGH from 31 to 60 gives the same results for these four pictures, so the exact number matters only if the app sends other values.
- **A "none = 0" picture is needed.** A farmer whose field recovered must now choose "few" and report 10%. The status does not change (0 and 10 are both below HIGH), but the stored answer is wrong and will mislead us when we tune the rules. The API and the engine already accept 0.
- **Lower case:** the engine returns `STABLE`; the API sends `stable` (the gateway converts it). The action reaches the app only as `next_action.key`, for example `fu.action.switch_or_escalate`.

## App changes this needs

For D (I did not edit `client/`):
1. **The expert button must follow `next_action`, not `status`.** `CheckinScreen.tsx` shows it only when `reply.status === 'worsening'`. In rows 4 and 5 the farmer would read "Contact your KVK" and see no button. Show it when `next_action.key` is `fu.action.switch_or_escalate`.
2. **Add a "none = 0" choice** to `hills.ts`, with a picture of ten healthy hills and a new text key.
3. **Update the mock** (`client/mock/server.mjs`). New spots alone now give `worsening`; they should give `stable` with `fu.action.repeat` (day 7) or `fu.action.switch_or_escalate` (day 14). It also ignores the %, and it fixes one action per status, so it cannot return `stable` with `switch_or_escalate`. The tests that assume one action per status need the same change (`CheckinScreen.test.tsx`).
4. **Day 14:** the screen always sends day 7 (`const DAY = 7`), so row 5 cannot happen until that changes.

For A: `/health/followup` is still a stub. It should build `next_action` from the engine's action, never from the status.

## Test cases for the code

The percentages 49 and 50 test HIGH (project rule, not POP).

| # | day | treated | new lesions | spreading | % | Expected status | Expected action | Checks |
|---|---|---|---|---|---|---|---|---|
| 1 | 7 | no | yes | yes | 90 | NOT_TREATED | REMIND | case d; row 1 wins over everything |
| 2 | 7 | yes | no | yes | 10 | WORSENING | SWITCH_OR_ESCALATE | spreading alone is enough |
| 3 | 7 | yes | yes | no | 49 | STABLE | REPEAT | case a; just below HIGH |
| 4 | 7 | yes | yes | no | 50 | WORSENING | SWITCH_OR_ESCALATE | exactly at HIGH |
| 5 | 7 | yes | no | no | 49 | IMPROVING | CONTINUE | just below HIGH |
| 6 | 7 | yes | no | no | 50 | STABLE | SWITCH_OR_ESCALATE | exactly at HIGH |
| 7 | 7 | yes | no | no | 90 | STABLE | SWITCH_OR_ESCALATE | case b, the contradictory answers |
| 8 | 14 | yes | yes | no | 10 | STABLE | SWITCH_OR_ESCALATE | case c, day 14 |

## Open questions for the team

1. **A:** is row 4 accepted, so ENGINE.md section 10 can be updated?
2. **A, D:** should an untreated crop that is spreading also show the expert button next to the reminder?
3. **A, D:** can the case store the % of hills at diagnosis? Then "improving" could mean "fewer than before".
4. **A, B:** what does REPEAT tell the farmer to do? No treatment row has `repeat_days` today (`docs/design/plan_generator.md`), so no plan contains a second spray, but the text says "Repeat the scheduled Day-7 care step".
5. **A:** after REPEAT or REMIND, when is the next check? (Also asked in `case_state_machine.md`, section 9.)
6. **B or an expert:** is 50% (project rule, not POP) a sensible value for HIGH?
