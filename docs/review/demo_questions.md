# Demo questions and pictures (DRAFT, Member B, 2026-12-21)

For the three demo photos: a clear blast leaf, a blurry photo, a hard case that escalates.

## 1. Which questions the engine is likely to ask

**How I found out.** Two sources: (a) `engine/NOTES.md` (C3 Day 6 first questions; C4 Day 9 step 5 "questions by position") and `engine/reports/simulation_v1.md`; (b) a scratch run of the real engine (`KrishimitraEngine`, default `EngineConfig`, `knowledge/likelihoods.csv`) on made-up CNN outputs for blast and brown_spot, answered with the true disease's `always`/`often` option. The scratch script is not in the repo. The CNN numbers are my assumptions, not a real photo. Stage bounds are still placeholders (20, 55, 90 days; `engine/NOTES.md`), so "vegetative" and "reproductive" below are only a sowing-date guess.

**Clear blast leaf: probably no question.** The CNN is right on 97.4% of clean photos and the engine asks 0.06 questions per case on average (`simulation_v1.md`, section 1). With a start belief at or above 0.85 the engine confirms at once. Scratch run, CNN 0.97 blast: no question, Confirm blast. If you want a question on stage, ask for the first one below.

**Blurry photo (blast against brown spot, close CNN scores):**

| Crop stage | Blast answers | Brown spot answers |
|---|---|---|
| before heading | 1. `q_lesion_shape` (spindle) 2. `q_leaf_colour` (brown) | 1. `q_lesion_shape` (oval) 2. `q_leaf_colour` 3. `q_spot_centre` (dark_uniform) |
| after heading | 1. `q_lesion_shape` 2. `q_head_look` (neck_dark) | 1. `q_lesion_shape` 2. `q_head_look` (none) |

In the scratch run the engine confirmed the right disease after 2 or 3 answers. This matches the report: the first question is always `q_lesion_shape` before heading, and `q_head_look` after heading is the first or second (`NOTES.md`, "questions by position"). `q_lesion_shape` is also the most asked question with a photo (433 times, +29.8 points, step 4).

**Hard case that escalates (CNN split, or no usable photo):** `q_lesion_location` first, then `q_lesion_shape`, then `q_leaf_colour` (blast) or `q_spot_centre` (brown spot) before heading, `q_grain_look` or `q_head_look` after heading. Three questions is the limit. Before heading, the scratch run ended in **Escalate, low_confidence** for both diseases, even with perfect answers. After heading, blast was still confirmed (`q_head_look` = neck_dark is strong), so use a before-heading case for the escalation demo. This also matches the report: without a photo the engine escalates about 80% of the time and always with `low_confidence` (`NOTES.md`, step 5).

**The 6 questions to prepare** (all have English text in `docs/contracts/message_keys_b.yaml`):

1. `q_lesion_shape`: spot shape (spindle, oval, streak, blotch). Evidence slide: `evidence_slide.md`.
2. `q_leaf_colour`: colour of the affected leaf (green, yellow or orange, brown).
3. `q_spot_centre`: middle of one spot (grey or whitish middle, dark brown all over, pale all over). Weak for blast against brown spot, both can show a grey centre; marked EXPERT REVIEW REQUIRED.
4. `q_lesion_location`: where the damage is (leaf, joint or neck, head or grains, whole plant, middle shoot, none). Broad question, asked first in the escalation case.
5. `q_head_look`: grain heads (after heading only; the farmer chooses Not sure if there are none).
6. `q_grain_look`: grains (after heading only).

## 2. Malayalam

Every question and option of the six has a Malayalam line with `ml_status: draft` and the note "Malayalam: CLAUDE DRAFT - CHECK" (the same hyphen spelling that the existing notes use). 22 of the 29 keys were already drafted on Day 6 to 8. **Today I added the 7 missing ones**, all for `q_lesion_location`:

| Key | English | Malayalam (CLAUDE DRAFT - CHECK) |
|---|---|---|
| `q.lesion_location` | Where on the plant do you see the damage? | ചെടിയുടെ ഏത് ഭാഗത്താണ് കേട് കാണുന്നത്? |
| `opt.lesion_location.leaf` | On the leaves | ഇലകളിൽ |
| `opt.lesion_location.node_or_neck` | At a stem joint, or just below the grain head | തണ്ടിലെ മുട്ടിൽ, അല്ലെങ്കിൽ കതിരിന് തൊട്ടുതാഴെ |
| `opt.lesion_location.grain_husk` | On the head (panicle) or the grains | കതിരിലോ നെന്മണികളിലോ |
| `opt.lesion_location.whole_plant` | The whole plant is stunted, yellow or wilting | ചെടി മുഴുവൻ മുരടിച്ചതോ മഞ്ഞളിച്ചതോ വാടിയതോ ആണ് |
| `opt.lesion_location.middle_shoot_dead` | The middle shoot has dried up | നടുവിലെ കൂമ്പ് ഉണങ്ങിപ്പോയി |
| `opt.lesion_location.none_seen` | I do not see any damage | ഒരു കേടും കാണുന്നില്ല |

"Not sure" uses `common.not_sure` (ഉറപ്പില്ല), owned by D. No disease or chemical name is in any of these lines. **You rewrite or confirm every line**; none is native-reviewed (`native_reviewed: 0` in `check_keys.py`). I did not change the 22 older drafts.

## 3. Pictures for the options

Source: `data/sources/image_plan.csv` and `data/sources/SHOT_LIST.md`.

**Status today, for every row:** no photo has been taken (the "Done" column of `SHOT_LIST.md` is empty, and no photo file is in the repo). "Team photo" below means "planned as `own-photo`, not yet taken". **No option has a licensed dataset image**: the Paddy Doctor photos are the only dataset we have, and their licence is "TBD, NOT VERIFIED" (`SOURCES.md` section 6, GAPS G52), so none may go in the app. I downloaded nothing.

| Question | Option | Picture needed (`image_plan.csv`) | Shot | Have it? |
|---|---|---|---|---|
| `q_lesion_shape` | spindle | Close-up of a leaf with long spots pointed at both ends | A1 (blast) | Team photo planned, not taken |
| | oval | Close-up of a leaf with small round or oval brown spots | B1 (brown spot) | Team photo planned, not taken |
| | streak | Close-up of a leaf with thin narrow lines between the veins | D1 | Team photo planned, not taken |
| | blotch | Close-up of an old leaf with uneven rust-coloured patches | G4 | Team photo planned, not taken |
| `q_spot_centre` | grey_centre | One leaf spot with a grey or whitish middle and a brown edge | A1 | Team photo planned, not taken |
| | dark_uniform | One leaf spot that is dark brown all over | B1 | Team photo planned, not taken |
| | pale_all | One leaf with whitish to pale yellow spots, no brown edge | none (downy mildew) | **TBD**, no source decided |
| `q_leaf_colour` | green | One leaf that is mostly green | H1 | Team photo planned, not taken |
| | yellow_orange | One leaf mostly yellow to orange, starting from the tip | G1 | Team photo planned, not taken |
| | brown | One leaf mostly brown and dried up, with joined spots | A2 | Team photo planned, not taken |
| `q_lesion_location` | none_seen | A whole healthy plant with no damage | H2 | Team photo planned, not taken |
| | **leaf, node_or_neck, grain_husk, whole_plant, middle_shoot_dead** | **not in `image_plan.csv` at all** | none | **Gap: no plan.** Possible reuse (my suggestion, B decides): leaf = A1 or B1; node_or_neck = A3; grain_husk = B2; middle_shoot_dead = E1; whole_plant = G2 |
| `q_head_look` | partly_out | A grain head only part of the way out of the sheath | G5 | Team photo planned, not taken (needs a field after heading) |
| | neck_dark | The neck just below the head, dark or broken | A3 | Team photo planned, not taken (after heading) |
| | white_empty | A whole grain head that is white and empty, among green plants | E3 | Team photo planned, not taken (after heading) |
| | none | A healthy grain head, fully out, with a green neck | H6 | Team photo planned, not taken (after heading) |
| `q_grain_look` | black_spots | Close-up of grains with black oval spots | B2 | Team photo planned, not taken (after heading) |
| | twisted_green | Twisted, tube-like grains, still green | none (downy mildew) | **TBD**, no source decided |
| | none | Close-up of clean, normally shaped grains | H7 | Team photo planned, not taken (after heading) |

Count: 18 options with a plan row, of which 16 are team photos not yet taken and 2 are TBD. 5 more options (`q_lesion_location`) have no plan row. 0 pictures exist.

**For the demo this means:** if the only real photos are the three demo photos, the option pictures will be missing for every question. The cheapest fix is to take the photos for the demo path only: A1, B1, A2 (and H1 for "green") cover `q_lesion_shape`, `q_spot_centre` and `q_leaf_colour` for blast and brown spot. The head and grain questions need a field with heads.
