# C5 report: questions, final thresholds, confident wrong answers (member C, engine)

1. **Questions:** remove none. No question is never asked, none averages below 0.05 bits; two need a fix in B's table (q_husk_colour, q_leaf_colour).
2. **Threshold:** raise confirm_threshold from 0.85 to **0.97**, keep 0.02 and 0.40. Confirmed accuracy goes from 98.8% (14770 of 14955) to 99.5% (14386 of 14455) on clean and from 98.5% (18517 of 18799) to 99.3% (17580 of 17708) on hard photos, but escalations rise from 1.0% (145 of 15100) to 4.3% (645 of 15100) and from 2.0% (381 of 19180) to 7.7% (1472 of 19180).
3. **Confident wrong:** 26 different photos fool the engine with 0 questions at 0.85. Keep both new options OFF: one global threshold does better than (a), and (b) asks about 0.2 more questions per case but reached only 2 of the 7 confident-wrong clean photos and none of the 7 hard copies in the hold-out half (too few cases to trust).

## What the numbers are

- **Not real farmers' photos.** The clean set is the real CNN's output on 1514 dataset test photos. The hard set is the CNN's output on 1929 script-damaged copies (blur, dark, overexposed) of 300 of those photos. The farmers' answers and crop stages are simulated.
- The simulated answers come from the same table the engine uses, so results are optimistic. T is never applied here; the files already hold scaled probabilities.
- **Repeats: 20** per photo and farmer. Farmer and stage seed 42, split seed 2026. A "run" is one photo with one set of simulated answers; repeats change the answers, not the photo. "Right confirm, all runs" counts an escalation as not right.
- Unless stated, tables use the *mistaken* farmer (20% wrong answers), the same farmer the selection rule uses.
- **Too few cases to trust** marks groups with fewer than 20 different photos.

**New split.** One half per source photo, used for its clean and all its hard copies; near-duplicate photos (`group_id` in `training/splits.csv`) also stay together. Tuning: 759 photos (150 with 970 hard copies). Hold-out: 755 photos (150 with 959 hard copies). In the old split 152 of the 300 hard source photos sat in the opposite half from their clean copy.

**Limit of this split.** It stops the leak, but it is not fresh data: Day 10 and 11 results already covered all these photos. The hold-out half was run only after `c5_choices.json` was written. The halves also differ by chance: at 0.85 the tuning half has 14 confident-wrong clean photos of 759, the hold-out half 7 of 755.

## 1. Questions

Simulated honest farmer, threshold 0.85, all photos (both halves), because this repeats the `simulation_v1.md` tables; ask counts and belief changes match that report. No setting is chosen here.

**Accuracy drop, two comparisons:**
- *Just before -> just after* (what `simulation_v1.md` supports): share of asks where the engine's top disease is the true one. This decides the flag.
- *With vs without*: the same photos and repeats run again with the question left out, counting right confirmations. This shows the effect on the final result. Answers after the left-out question can differ by chance, so small differences mean nothing.

**(a) Never asked:** none overall. Without a photo, q_grain_head, q_plant_height and q_white_marks are not asked.
**(b) Average gain below 0.05 bits:** none. Lowest at 0.85: 0.242 (q_plant_height, hard, 13 asks). Lowest at 0.97: 0.132 (q_yellow_start, clean, 400 asks).
**(c) Accuracy drop:** q_husk_colour (clean), q_leaf_colour and q_shoot_pull (no photo).

### Clean photos

| question | asks | avg gain (bits) | right belief: just before -> just after | right confirm: with vs without the question | wrong confirms: with vs without | note |
|---|---|---|---|---|---|---|
| q_grain_head | 2 (1 photos) | 0.269 | 100.0% (2 of 2) -> 100.0% (2 of 2) | 50.0% (1 of 2) vs 100.0% (2 of 2) | 0 vs 0 of 2 | too few cases to trust; fewer right confirms with it |
| q_grain_look | 109 (12 photos) | 0.422 | 57.8% (63 of 109) -> 83.5% (91 of 109) | 67.9% (74 of 109) vs 62.4% (68 of 109) | 4 vs 3 of 109 | too few cases to trust |
| q_head_look | 157 (16 photos) | 0.435 | 38.9% (61 of 157) -> 66.9% (105 of 157) | 42.0% (66 of 157) vs 32.5% (51 of 157) | 6 vs 8 of 157 | too few cases to trust |
| q_husk_colour | 77 (8 photos) | 0.554 | 85.7% (66 of 77) -> 77.9% (60 of 77) | 76.6% (59 of 77) vs 77.9% (60 of 77) | 0 vs 1 of 77 | too few cases to trust; belief drops; fewer right confirms with it |
| q_insects_seen | 124 (15 photos) | 0.479 | 43.5% (54 of 124) -> 46.0% (57 of 124) | 36.3% (45 of 124) vs 34.7% (43 of 124) | 5 vs 4 of 124 | too few cases to trust |
| q_leaf_colour | 92 (19 photos) | 0.298 | 53.3% (49 of 92) -> 73.9% (68 of 92) | 42.4% (39 of 92) vs 40.2% (37 of 92) | 3 vs 2 of 92 | too few cases to trust |
| q_lesion_location | 258 (21 photos) | 0.434 | 79.5% (205 of 258) -> 83.3% (215 of 258) | 79.5% (205 of 258) vs 72.5% (187 of 258) | 3 vs 3 of 258 |  |
| q_lesion_shape | 439 (31 photos) | 0.501 | 42.1% (185 of 439) -> 73.1% (321 of 439) | 60.6% (266 of 439) vs 56.7% (249 of 439) | 23 vs 12 of 439 |  |
| q_plant_height | 8 (4 photos) | 0.316 | 50.0% (4 of 8) -> 87.5% (7 of 8) | 12.5% (1 of 8) vs 0.0% (0 of 8) | 1 vs 0 of 8 | too few cases to trust |
| q_shoot_number | 52 (7 photos) | 0.344 | 84.6% (44 of 52) -> 84.6% (44 of 52) | 51.9% (27 of 52) vs 51.9% (27 of 52) | 1 vs 0 of 52 | too few cases to trust |
| q_shoot_pull | 21 (2 photos) | 0.519 | 100.0% (21 of 21) -> 100.0% (21 of 21) | 100.0% (21 of 21) vs 85.7% (18 of 21) | 0 vs 0 of 21 | too few cases to trust |
| q_spot_centre | 61 (8 photos) | 0.403 | 59.0% (36 of 61) -> 82.0% (50 of 61) | 77.0% (47 of 61) vs 63.9% (39 of 61) | 2 vs 0 of 61 | too few cases to trust |
| q_spots_or_yellowing | 190 (20 photos) | 0.396 | 54.7% (104 of 190) -> 80.5% (153 of 190) | 69.5% (132 of 190) vs 66.3% (126 of 190) | 8 vs 10 of 190 |  |
| q_white_marks | 88 (17 photos) | 0.445 | 54.5% (48 of 88) -> 87.5% (77 of 88) | 68.2% (60 of 88) vs 59.1% (52 of 88) | 4 vs 1 of 88 | too few cases to trust |
| q_yellow_start | 48 (7 photos) | 0.260 | 27.1% (13 of 48) -> 37.5% (18 of 48) | 25.0% (12 of 48) vs 35.4% (17 of 48) | 5 vs 5 of 48 | too few cases to trust; fewer right confirms with it |

### Hard photos

| question | asks | avg gain (bits) | right belief: just before -> just after | right confirm: with vs without the question | wrong confirms: with vs without | note |
|---|---|---|---|---|---|---|
| q_grain_head | 2 (2 photos) | 0.304 | 50.0% (1 of 2) -> 50.0% (1 of 2) | 50.0% (1 of 2) vs 50.0% (1 of 2) | 0 vs 0 of 2 | too few cases to trust |
| q_grain_look | 355 (24 photos) | 0.455 | 58.3% (207 of 355) -> 73.5% (261 of 355) | 67.9% (241 of 355) vs 62.5% (222 of 355) | 20 vs 15 of 355 |  |
| q_head_look | 355 (28 photos) | 0.419 | 49.6% (176 of 355) -> 72.4% (257 of 355) | 46.2% (164 of 355) vs 38.6% (137 of 355) | 7 vs 9 of 355 |  |
| q_husk_colour | 77 (18 photos) | 0.478 | 59.7% (46 of 77) -> 62.3% (48 of 77) | 26.0% (20 of 77) vs 29.9% (23 of 77) | 2 vs 1 of 77 | too few cases to trust; fewer right confirms with it (in both halves) |
| q_insects_seen | 553 (34 photos) | 0.435 | 50.6% (280 of 553) -> 69.8% (386 of 553) | 54.4% (301 of 553) vs 47.6% (263 of 553) | 30 vs 38 of 553 |  |
| q_leaf_colour | 355 (39 photos) | 0.297 | 66.2% (235 of 355) -> 73.2% (260 of 355) | 44.5% (158 of 355) vs 44.2% (157 of 355) | 12 vs 3 of 355 |  |
| q_lesion_location | 1098 (41 photos) | 0.508 | 71.5% (785 of 1098) -> 74.6% (819 of 1098) | 64.5% (708 of 1098) vs 60.6% (665 of 1098) | 26 vs 33 of 1098 |  |
| q_lesion_shape | 850 (40 photos) | 0.421 | 48.0% (408 of 850) -> 58.8% (500 of 850) | 48.4% (411 of 850) vs 45.1% (383 of 850) | 46 vs 54 of 850 |  |
| q_plant_height | 13 (6 photos) | 0.242 | 38.5% (5 of 13) -> 46.2% (6 of 13) | 7.7% (1 of 13) vs 7.7% (1 of 13) | 0 vs 0 of 13 | too few cases to trust |
| q_shoot_number | 235 (17 photos) | 0.348 | 45.1% (106 of 235) -> 50.6% (119 of 235) | 35.7% (84 of 235) vs 26.8% (63 of 235) | 17 vs 18 of 235 | too few cases to trust |
| q_shoot_pull | 26 (4 photos) | 0.541 | 84.6% (22 of 26) -> 84.6% (22 of 26) | 80.8% (21 of 26) vs 80.8% (21 of 26) | 1 vs 1 of 26 | too few cases to trust |
| q_spot_centre | 88 (14 photos) | 0.348 | 59.1% (52 of 88) -> 65.9% (58 of 88) | 55.7% (49 of 88) vs 58.0% (51 of 88) | 1 vs 1 of 88 | too few cases to trust; fewer right confirms with it |
| q_spots_or_yellowing | 618 (44 photos) | 0.368 | 40.6% (251 of 618) -> 68.6% (424 of 618) | 51.3% (317 of 618) vs 43.0% (266 of 618) | 45 vs 40 of 618 |  |
| q_white_marks | 529 (42 photos) | 0.449 | 48.0% (254 of 529) -> 78.6% (416 of 529) | 63.3% (335 of 529) vs 62.8% (332 of 529) | 44 vs 36 of 529 |  |
| q_yellow_start | 432 (28 photos) | 0.285 | 69.9% (302 of 432) -> 71.3% (308 of 432) | 48.8% (211 of 432) vs 49.3% (213 of 432) | 15 vs 19 of 432 | fewer right confirms with it |

### No photo (symptom-only)

| question | asks | avg gain (bits) | right belief: just before -> just after | right confirm: with vs without the question | wrong confirms: with vs without | note |
|---|---|---|---|---|---|---|
| q_grain_head | 0 | not available | not available | not available | not available | never asked on this path |
| q_grain_look | 2677 (626 photos) | 0.481 | 49.8% (1333 of 2677) -> 56.4% (1510 of 2677) | 4.1% (109 of 2677) vs 11.1% (296 of 2677) | 18 vs 32 of 2677 | fewer right confirms with it (in both halves) |
| q_head_look | 4975 (752 photos) | 0.527 | 40.7% (2025 of 4975) -> 50.5% (2511 of 4975) | 13.1% (651 of 4975) vs 1.5% (75 of 4975) | 54 vs 6 of 4975 |  |
| q_husk_colour | 2277 (618 photos) | 0.584 | 24.2% (550 of 2277) -> 37.5% (854 of 2277) | 23.3% (531 of 2277) vs 12.3% (281 of 2277) | 136 vs 15 of 2277 |  |
| q_insects_seen | 5100 (837 photos) | 0.489 | 13.6% (695 of 5100) -> 60.8% (3101 of 5100) | 0.0% (0 of 5100) vs 0.0% (0 of 5100) | 0 vs 0 of 5100 |  |
| q_leaf_colour | 7720 (1114 photos) | 0.313 | 79.0% (6098 of 7720) -> 77.0% (5942 of 7720) | 49.1% (3790 of 7720) vs 49.1% (3790 of 7720) | 161 vs 210 of 7720 | belief drops |
| q_lesion_location | 30280 (1514 photos) | 0.602 | 4.6% (1400 of 30280) -> 35.6% (10782 of 30280) | 25.8% (7824 of 30280) vs 18.9% (5732 of 30280) | 427 vs 384 of 30280 |  |
| q_lesion_shape | 17718 (1502 photos) | 0.527 | 13.5% (2391 of 17718) -> 37.8% (6700 of 17718) | 5.0% (882 of 17718) vs 8.4% (1482 of 17718) | 33 vs 89 of 17718 | fewer right confirms with it (in both halves) |
| q_plant_height | 0 | not available | not available | not available | not available | never asked on this path |
| q_shoot_number | 2073 (622 photos) | 0.416 | 18.9% (391 of 2073) -> 34.2% (709 of 2073) | 0.0% (0 of 2073) vs 0.0% (0 of 2073) | 0 vs 0 of 2073 |  |
| q_shoot_pull | 2181 (488 photos) | 0.614 | 73.8% (1609 of 2181) -> 72.6% (1584 of 2181) | 70.5% (1538 of 2181) vs 59.6% (1299 of 2181) | 47 vs 38 of 2181 | belief drops |
| q_spot_centre | 1281 (423 photos) | 0.336 | 52.1% (668 of 1281) -> 57.3% (734 of 1281) | 0.0% (0 of 1281) vs 0.0% (0 of 1281) | 0 vs 0 of 1281 |  |
| q_spots_or_yellowing | 5615 (1073 photos) | 0.321 | 78.8% (4427 of 5615) -> 79.0% (4435 of 5615) | 58.9% (3307 of 5615) vs 57.7% (3241 of 5615) | 152 vs 211 of 5615 |  |
| q_white_marks | 0 | not available | not available | not available | not available | never asked on this path |
| q_yellow_start | 5470 (1337 photos) | 0.501 | 47.4% (2595 of 5470) -> 54.9% (3002 of 5470) | 28.7% (1572 of 5470) vs 24.1% (1316 of 5470) | 48 vs 107 of 5470 |  |

### Proposals

**1. q_husk_colour: FIX (keep it).**
- Clean photos: right belief 85.7% (66 of 77) -> 77.9% (60 of 77), from only 8 photos, so too few cases to trust. No photo: it improves, 24.2% (550 of 2277) -> 37.5% (854 of 2277), 618 photos.
- The real problem is wrong confirmations with no photo: with vs without the question, 136 vs 15 of 2277 cases are confirmed wrongly (and 531 vs 281 of 2277 correctly).
- Cause: for bacterial_panicle_blight "two_colours" is `always`, for all 9 other classes `rarely`, mostly with the note "NOT DESCRIBED". One "two_colours" answer is then almost proof. At least 131 of the 136 wrong cases are other diseases confirmed as bacterial_panicle_blight after "two_colours" (blast 38, brown_spot 35, tungro 20).
- Please check: can blast or brown_spot also give two-coloured husks? If yes, raise `two_colours` from `rarely` to `sometimes` for them. Is `always` right for bacterial_panicle_blight, or `often`?

**2. q_leaf_colour: FIX (keep it).**
- No photo: right belief 79.0% (6098 of 7720) -> 77.0% (5942 of 7720), 1114 photos. Right confirmations do not change: 3790 vs 3790 of 7720. Wrong ones go down with it: 161 vs 210 of 7720. With a photo the belief improves.
- Main wrong moves: blast to bacterial_panicle_blight after "green" (148 times), brown_spot to bacterial_panicle_blight after "green" (135), normal to dead_heart after "yellow_orange" (170).
- Please check: brown_spot has "brown" = `rarely` ("NOT DESCRIBED") but "yellow_orange" = `sometimes`; blast "green" = `sometimes` is a judgment. The normal to dead_heart moves come from rare healthy-plant answers and need no change.

**3. q_shoot_pull: KEEP, no change needed.**
- No photo: right belief 73.8% (1609 of 2181) -> 72.6% (1584 of 2181), 488 photos. But it helps the final result: right confirmations 1538 vs 1299 of 2181 with vs without.
- The drop is dead_heart to bacterial_leaf_blight after "not_easy" (66 times): the farmer gives the answer you marked `rarely` for dead_heart. That is expected.

**Rarely asked: KEEP all three, too little data to judge.**
- q_grain_head: 2 asks on clean (1 photo) and 2 on hard (2 photos), never without a photo. At the new threshold 0.97 it is asked more: 30 (3 photos), 15 (7 photos) and 667 (170 photos).
- q_plant_height: 8 asks on clean (4 photos), 13 on hard (6 photos), never without a photo.
- q_white_marks: never asked without a photo, but useful with one: 48.0% (254 of 529) -> 78.6% (416 of 529) on hard photos (42 photos).

**For me, not for you.** Without a photo, q_lesion_shape and q_grain_look lower the number of right confirmations (with vs without: 882 vs 1482 of 17718; 109 vs 296 of 2677), although each raises the belief when asked. The engine picks one question at a time and has only 3, so a good question can push out a better pair. With a photo both help. I will look at this in the engine; do not change those rows for it.

**Check at the new threshold 0.97** (it changes which questions are asked; right belief before -> after):

| question | clean photos | hard photos | no photo |
|---|---|---|---|
| q_husk_colour | 156 asks, 24 photos, 79.5% (124 of 156) -> 75.6% (118 of 156) | 276 asks, 35 photos, 87.0% (240 of 276) -> 85.9% (237 of 276) | 2277 asks, 618 photos, 24.2% (550 of 2277) -> 37.5% (854 of 2277) |
| q_leaf_colour | 640 asks, 116 photos, 82.0% (525 of 640) -> 83.3% (533 of 640) | 1373 asks, 119 photos, 89.1% (1224 of 1373) -> 91.3% (1253 of 1373) | 9063 asks, 1156 photos, 81.8% (7412 of 9063) -> 80.1% (7256 of 9063) |
| q_shoot_pull | 66 asks, 8 photos, 100.0% (66 of 66) -> 98.5% (65 of 66), too few cases to trust | 113 asks, 12 photos, 95.6% (108 of 113) -> 96.5% (109 of 113), too few cases to trust | 2181 asks, 488 photos, 73.8% (1609 of 2181) -> 72.6% (1584 of 2181) |
| q_grain_head | 30 asks, 3 photos, 86.7% (26 of 30) -> 90.0% (27 of 30), too few cases to trust | 15 asks, 7 photos, 60.0% (9 of 15) -> 73.3% (11 of 15), too few cases to trust | 667 asks, 170 photos, 79.6% (531 of 667) -> 79.6% (531 of 667) |
| q_plant_height | 135 asks, 21 photos, 74.8% (101 of 135) -> 80.0% (108 of 135) | 148 asks, 30 photos, 88.5% (131 of 148) -> 90.5% (134 of 148) | not asked |
| q_white_marks | 330 asks, 62 photos, 79.4% (262 of 330) -> 91.8% (303 of 330) | 1194 asks, 77 photos, 72.5% (866 of 1194) -> 85.9% (1026 of 1194) | not asked |

Ready-to-send message: `c5_message_for_sulfa.md`.

## 2. Final thresholds

**Rule** (same as Day 11, tuning half only, mistaken farmer, the worse of clean and hard): confident-wrong rate not above the default's; escalation at most 15% (with the cap); then the best confirmed accuracy; settings within 0.2 points count as equal and the one closest to the default wins. Grid: 9 confirm x 3 gain x 3 OOD = 81 settings.

**Chosen: confirm_threshold 0.97, min_info_gain_bits 0.02, ood_max_prob 0.40, with AND without the cap.** The best value is not at the edge of the grid any more.

### With and without the 15% cap (tuning half, gain 0.02, OOD 0.40 for the last two columns)

| confirm | settings allowed WITH the 15% cap | settings allowed WITHOUT the cap | worst tuning accuracy (clean or hard) | worst tuning escalation |
|---|---|---|---|---|
| 0.70 | 0 of 9 | 0 of 9 | 96.35% (18528 of 19229), hard | 0.88% (171 of 19400), hard |
| 0.75 | 0 of 9 | 0 of 9 | 96.43% (18501 of 19185), hard | 1.11% (215 of 19400), hard |
| 0.80 | 0 of 9 | 0 of 9 | 96.78% (18450 of 19064), hard | 1.73% (336 of 19400), hard |
| 0.85 | 9 of 9 | 9 of 9 | 97.32% (18367 of 18873), hard | 2.72% (527 of 19400), hard |
| 0.90 | 9 of 9 | 9 of 9 | 97.84% (18252 of 18654), hard | 3.85% (746 of 19400), hard |
| 0.95 | 9 of 9 | 9 of 9 | 98.08% (17841 of 18191), hard | 6.23% (1209 of 19400), hard |
| 0.97 | 9 of 9 | 9 of 9 | 98.26% (17358 of 17665), hard | 8.94% (1735 of 19400), hard |
| 0.98 | 6 of 9 | 9 of 9 | 98.34% (16777 of 17061), hard | 12.06% (2339 of 19400), hard |
| 0.99 | 0 of 9 | 9 of 9 | 98.27% (14575 of 14831), hard | 23.55% (4569 of 19400), hard |

The cap removes every 0.99 setting and three of the 0.98 settings. It does not change the choice: without it, 0.98 is still the best single setting and 0.97 is within 0.2 points of it. 0.99 is not better on the tuning half's hard photos and escalates about a fifth of all cases, so the cap hides no better option there. For openness: on the hold-out half 0.99 does have the highest accuracy, but it escalates 18.1% (2735 of 15100) of clean and 23.6% (4530 of 19180) of hard cases.

### Tuning half, clean

| confirm | confirmed accuracy | right confirm, all runs | escalated | confident-wrong photos (0 questions) | avg questions |
|---|---|---|---|---|---|
| 0.70 | 97.52% (14762 of 15138) | 97.25% (14762 of 15180) | 0.28% (42 of 15180) | 15 of 759 | 0.03 (446 in 15180 runs) |
| 0.75 | 97.61% (14762 of 15123) | 97.25% (14762 of 15180) | 0.38% (57 of 15180) | 14 of 759 | 0.04 (604 in 15180 runs) |
| 0.80 | 97.67% (14746 of 15098) | 97.14% (14746 of 15180) | 0.54% (82 of 15180) | 14 of 759 | 0.05 (758 in 15180 runs) |
| 0.85 (default) | 97.72% (14708 of 15051) | 96.89% (14708 of 15180) | 0.85% (129 of 15180) | 14 of 759 | 0.06 (970 in 15180 runs) |
| 0.90 | 98.21% (14674 of 14941) | 96.67% (14674 of 15180) | 1.57% (239 of 15180) | 11 of 759 | 0.09 (1409 in 15180 runs) |
| 0.95 | 98.90% (14520 of 14681) | 95.65% (14520 of 15180) | 3.29% (499 of 15180) | 6 of 759 | 0.19 (2836 in 15180 runs) |
| 0.97 **(chosen)** | 99.06% (14292 of 14427) | 94.15% (14292 of 15180) | 4.96% (753 of 15180) | 5 of 759 | 0.29 (4327 in 15180 runs) |
| 0.98 | 99.12% (13951 of 14075) | 91.90% (13951 of 15180) | 7.28% (1105 of 15180) | 5 of 759 | 0.43 (6588 in 15180 runs) |
| 0.99 | 99.33% (12293 of 12376) | 80.98% (12293 of 15180) | 18.47% (2804 of 15180) | 3 of 759 | 0.79 (12064 in 15180 runs) |

### Tuning half, hard

| confirm | confirmed accuracy | right confirm, all runs | escalated | confident-wrong photos (0 questions) | avg questions |
|---|---|---|---|---|---|
| 0.70 | 96.35% (18528 of 19229) | 95.51% (18528 of 19400) | 0.88% (171 of 19400) | 24 of 970 (11 of 150 source photos) | 0.08 (1540 in 19400 runs) |
| 0.75 | 96.43% (18501 of 19185) | 95.37% (18501 of 19400) | 1.11% (215 of 19400) | 24 of 970 (11 of 150 source photos) | 0.09 (1765 in 19400 runs) |
| 0.80 | 96.78% (18450 of 19064) | 95.10% (18450 of 19400) | 1.73% (336 of 19400) | 21 of 970 (9 of 150 source photos) | 0.13 (2457 in 19400 runs) |
| 0.85 (default) | 97.32% (18367 of 18873) | 94.68% (18367 of 19400) | 2.72% (527 of 19400) | 16 of 970 (5 of 150 source photos) | 0.17 (3253 in 19400 runs) |
| 0.90 | 97.84% (18252 of 18654) | 94.08% (18252 of 19400) | 3.85% (746 of 19400) | 14 of 970 (4 of 150 source photos) | 0.22 (4195 in 19400 runs) |
| 0.95 | 98.08% (17841 of 18191) | 91.96% (17841 of 19400) | 6.23% (1209 of 19400) | 14 of 970 (4 of 150 source photos) | 0.34 (6598 in 19400 runs) |
| 0.97 **(chosen)** | 98.26% (17358 of 17665) | 89.47% (17358 of 19400) | 8.94% (1735 of 19400) | 12 of 970 (3 of 150 source photos) | 0.48 (9275 in 19400 runs) |
| 0.98 | 98.34% (16777 of 17061) | 86.48% (16777 of 19400) | 12.06% (2339 of 19400) | 12 of 970 (3 of 150 source photos) | 0.65 (12660 in 19400 runs) |
| 0.99 | 98.27% (14575 of 14831) | 75.13% (14575 of 19400) | 23.55% (4569 of 19400) | 12 of 970 (3 of 150 source photos) | 0.99 (19198 in 19400 runs) |

### Hold-out half, clean

| confirm | confirmed accuracy | right confirm, all runs | escalated | confident-wrong photos (0 questions) | avg questions |
|---|---|---|---|---|---|
| 0.70 | 98.45% (14815 of 15049) | 98.11% (14815 of 15100) | 0.34% (51 of 15100) | 8 of 755 | 0.03 (419 in 15100 runs) |
| 0.75 | 98.52% (14807 of 15029) | 98.06% (14807 of 15100) | 0.47% (71 of 15100) | 8 of 755 | 0.03 (510 in 15100 runs) |
| 0.80 | 98.60% (14806 of 15016) | 98.05% (14806 of 15100) | 0.56% (84 of 15100) | 7 of 755 | 0.04 (639 in 15100 runs) |
| 0.85 (default) | 98.76% (14770 of 14955) | 97.81% (14770 of 15100) | 0.96% (145 of 15100) | 7 of 755 | 0.06 (903 in 15100 runs) |
| 0.90 | 99.09% (14728 of 14864) | 97.54% (14728 of 15100) | 1.56% (236 of 15100) | 5 of 755 | 0.09 (1422 in 15100 runs) |
| 0.95 | 99.39% (14606 of 14696) | 96.73% (14606 of 15100) | 2.68% (404 of 15100) | 3 of 755 | 0.15 (2214 in 15100 runs) |
| 0.97 **(chosen)** | 99.52% (14386 of 14455) | 95.27% (14386 of 15100) | 4.27% (645 of 15100) | 2 of 755 | 0.25 (3738 in 15100 runs) |
| 0.98 | 99.59% (14013 of 14070) | 92.80% (14013 of 15100) | 6.82% (1030 of 15100) | 2 of 755 | 0.42 (6369 in 15100 runs) |
| 0.99 | 99.71% (12329 of 12365) | 81.65% (12329 of 15100) | 18.11% (2735 of 15100) | 1 of 755 | 0.80 (12146 in 15100 runs) |

### Hold-out half, hard

| confirm | confirmed accuracy | right confirm, all runs | escalated | confident-wrong photos (0 questions) | avg questions |
|---|---|---|---|---|---|
| 0.70 | 97.68% (18591 of 19032) | 96.93% (18591 of 19180) | 0.77% (148 of 19180) | 15 of 959 (7 of 150 source photos) | 0.07 (1349 in 19180 runs) |
| 0.75 | 97.85% (18597 of 19005) | 96.96% (18597 of 19180) | 0.91% (175 of 19180) | 13 of 959 (7 of 150 source photos) | 0.08 (1552 in 19180 runs) |
| 0.80 | 98.30% (18593 of 18915) | 96.94% (18593 of 19180) | 1.38% (265 of 19180) | 9 of 959 (4 of 150 source photos) | 0.11 (2046 in 19180 runs) |
| 0.85 (default) | 98.50% (18517 of 18799) | 96.54% (18517 of 19180) | 1.99% (381 of 19180) | 7 of 959 (3 of 150 source photos) | 0.14 (2631 in 19180 runs) |
| 0.90 | 98.87% (18403 of 18613) | 95.95% (18403 of 19180) | 2.96% (567 of 19180) | 5 of 959 (3 of 150 source photos) | 0.19 (3689 in 19180 runs) |
| 0.95 | 99.16% (18038 of 18190) | 94.05% (18038 of 19180) | 5.16% (990 of 19180) | 4 of 959 (2 of 150 source photos) | 0.31 (5988 in 19180 runs) |
| 0.97 **(chosen)** | 99.28% (17580 of 17708) | 91.66% (17580 of 19180) | 7.67% (1472 of 19180) | 4 of 959 (2 of 150 source photos) | 0.45 (8668 in 19180 runs) |
| 0.98 | 99.36% (16995 of 17104) | 88.61% (16995 of 19180) | 10.82% (2076 of 19180) | 4 of 959 (2 of 150 source photos) | 0.63 (12089 in 19180 runs) |
| 0.99 | 99.73% (14610 of 14650) | 76.17% (14610 of 19180) | 23.62% (4530 of 19180) | 1 of 959 (1 of 150 source photos) | 1.01 (19328 in 19180 runs) |

### What each step costs (hold-out half)

| step | set | wrong confirms avoided (runs) | right confirms lost (runs) | right lost per wrong avoided |
|---|---|---|---|---|
| 0.85 to 0.90 | clean | 49 of 15100 | 42 of 15100 | 0.9 |
| 0.85 to 0.90 | hard | 72 of 19180 | 114 of 19180 | 1.6 |
| 0.90 to 0.95 | clean | 46 of 15100 | 122 of 15100 | 2.7 |
| 0.90 to 0.95 | hard | 58 of 19180 | 365 of 19180 | 6.3 |
| 0.95 to 0.97 | clean | 21 of 15100 | 220 of 15100 | 10.5 |
| 0.95 to 0.97 | hard | 24 of 19180 | 458 of 19180 | 19.1 |
| 0.97 to 0.98 | clean | 12 of 15100 | 373 of 15100 | 31.1 |
| 0.97 to 0.98 | hard | 19 of 19180 | 585 of 19180 | 30.8 |
| 0.98 to 0.99 | clean | 21 of 15100 | 1684 of 15100 | 80.2 |
| 0.98 to 0.99 | hard | 69 of 19180 | 2385 of 19180 | 34.6 |

**The trade-off:** each step up avoids fewer wrong answers and loses more right ones (these go to an expert instead). The rule looks only at confirmed accuracy, so it does not weigh this. On the tuning half, 0.95 missed the 0.2-point tie by little: its worst accuracy is 0.26 points below the best setting's at gain 0.02 and OOD 0.40. If expert time is short, 0.95 is a reasonable choice.

### The other two settings (hold-out half, confirm 0.97)

| set | min_info_gain_bits | confirmed accuracy | escalated | confident-wrong photos |
|---|---|---|---|---|
| clean | 0.01 | 99.52% (14387 of 14456) | 4.26% (644 of 15100) | 2 |
| clean | 0.02 | 99.52% (14386 of 14455) | 4.27% (645 of 15100) | 2 |
| clean | 0.05 | 99.55% (14284 of 14349) | 4.97% (751 of 15100) | 2 |
| hard | 0.01 | 99.28% (17580 of 17708) | 7.67% (1472 of 19180) | 4 |
| hard | 0.02 | 99.28% (17580 of 17708) | 7.67% (1472 of 19180) | 4 |
| hard | 0.05 | 99.27% (17206 of 17332) | 9.64% (1848 of 19180) | 4 |

| set | ood_max_prob | confirmed accuracy | escalated | confident-wrong photos |
|---|---|---|---|---|
| clean | 0.3 | 99.52% (14386 of 14455) | 4.27% (645 of 15100) | 2 |
| clean | 0.4 | 99.52% (14386 of 14455) | 4.27% (645 of 15100) | 2 |
| clean | 0.5 | 99.52% (14386 of 14455) | 4.27% (645 of 15100) | 2 |
| hard | 0.3 | 99.28% (17585 of 17712) | 7.65% (1468 of 19180) | 4 |
| hard | 0.4 | 99.28% (17580 of 17708) | 7.67% (1472 of 19180) | 4 |
| hard | 0.5 | 99.29% (17529 of 17655) | 7.95% (1525 of 19180) | 4 |

- **min_info_gain_bits 0.02: keep.** 0.01 gives almost the same result; 0.05 adds escalations with no clear gain in accuracy. (At 0.85 this made no real difference; at 0.97 it does.)
- **ood_max_prob 0.40: keep, but this is not proof that it works.** Every photo here is a rice leaf, so the data only shows the cost of the cut-off, not whether it catches photos that are not rice. Hold-out photos below 0.40: 0 of 755 clean and 6 of 959 hard copies, too few cases to trust.

### Old split, already seen, for comparison only

Day 11 hold-out half, 5 repeats, mistaken farmer. Counts are worked out from the rates in `threshold_sweep.csv`.

| set | confirm | confirmed accuracy | escalated | confident-wrong (runs) |
|---|---|---|---|---|
| clean | 0.85 | 97.8% (3670 of 3751) | 0.6% (24 of 3775) | 1.9% (70 of 3775) |
| clean | 0.95 | 98.9% (3636 of 3677) | 2.6% (98 of 3775) | 0.9% (35 of 3775) |
| hard | 0.85 | 98.2% (4487 of 4571) | 2.0% (94 of 4665) | 1.0% (45 of 4665) |
| hard | 0.95 | 98.8% (4376 of 4429) | 5.1% (236 of 4665) | 0.8% (35 of 4665) |

**A's config (read only):** not hard-coded. `backend/app/engine_adapter.py` reads `backend/app/engine_config.yaml`, which still says 0.85 / 3 / 0.40 / 0.02. Ready-to-send message: `c5_message_for_navya.md`.

## 3. Confident wrong answers

Confirmed with 0 questions at the default 0.85 and wrong: **21 of 1514 clean photos and 23 of 1929 hard copies, 26 different source photos.** Same list as a file: `c5_confident_wrong.csv`.

### Clean set

| half | photo | true class | CNN class | CNN probability | engine probability |
|---|---|---|---|---|---|
| tuning | 102617.jpg | bacterial_leaf_blight | brown_spot | 0.9505 | 0.9249 |
| tuning | 107554.jpg | bacterial_leaf_streak | brown_spot | 0.9939 | 0.9933 |
| tuning | 101385.jpg | blast | downy_mildew | 0.8523 | 0.9352 |
| tuning | 101290.jpg | blast | normal | 0.9173 | 0.9020 |
| holdout | 101519.jpg | blast | normal | 0.9707 | 0.9659 |
| holdout | 100892.jpg | brown_spot | bacterial_leaf_blight | 0.7606 | 0.8668 |
| holdout | 101827.jpg | brown_spot | tungro | 0.9009 | 0.8893 |
| tuning | 100625.jpg | downy_mildew | bacterial_leaf_blight | 0.8957 | 0.9317 |
| holdout | 105630.jpg | downy_mildew | blast | 0.9721 | 0.9363 |
| holdout | 102498.jpg | downy_mildew | brown_spot | 0.9970 | 0.9977 |
| tuning | 108650.jpg | downy_mildew | brown_spot | 0.9901 | 0.9890 |
| tuning | 109042.jpg | downy_mildew | brown_spot | 0.9207 | 0.8768 |
| holdout | 100103.jpg | hispa | bacterial_leaf_blight | 0.9519 | 0.9486 |
| tuning | 107832.jpg | hispa | downy_mildew | 0.7739 | 0.8620 |
| tuning | 102708.jpg | hispa | normal | 0.9766 | 0.9684 |
| tuning | 101692.jpg | normal | bacterial_panicle_blight | 0.7493 | 0.9265 |
| tuning | 103759.jpg | normal | bacterial_panicle_blight | 0.9502 | 0.9854 |
| tuning | 108902.jpg | normal | downy_mildew | 0.9994 | 0.9997 |
| holdout | 108705.jpg | normal | hispa | 0.9890 | 0.9842 |
| tuning | 109792.jpg | normal | tungro | 0.8355 | 0.8808 |
| tuning | 103798.jpg | tungro | downy_mildew | 0.9988 | 0.9993 |

### Hard set

| half | photo | true class | CNN class | CNN probability | engine probability |
|---|---|---|---|---|---|
| tuning | 105374__motion_s4.jpg | bacterial_leaf_blight | tungro | 0.9718 | 0.9650 |
| holdout | 108673__motion_s4.jpg | bacterial_leaf_blight | tungro | 0.9368 | 0.9385 |
| tuning | 107554__dark_s1.jpg | bacterial_leaf_streak | brown_spot | 0.9956 | 0.9945 |
| tuning | 107554__dark_s2.jpg | bacterial_leaf_streak | brown_spot | 0.9935 | 0.9916 |
| tuning | 107554__overexposed_s1.jpg | bacterial_leaf_streak | brown_spot | 0.9947 | 0.9939 |
| tuning | 107554__overexposed_s2.jpg | bacterial_leaf_streak | brown_spot | 0.9720 | 0.9689 |
| holdout | 101519__dark_s1.jpg | blast | normal | 0.9889 | 0.9853 |
| holdout | 101519__dark_s2.jpg | blast | normal | 0.9932 | 0.9882 |
| holdout | 101519__dark_s3.jpg | blast | normal | 0.9960 | 0.9916 |
| holdout | 101519__overexposed_s1.jpg | blast | normal | 0.8887 | 0.8801 |
| tuning | 107786__motion_s2.jpg | dead_heart | downy_mildew | 0.7560 | 0.8741 |
| tuning | 107786__motion_s3.jpg | dead_heart | downy_mildew | 0.9890 | 0.9938 |
| tuning | 101178__overexposed_s2.jpg | downy_mildew | hispa | 0.9490 | 0.8974 |
| tuning | 108902__dark_s1.jpg | normal | downy_mildew | 0.9994 | 0.9996 |
| tuning | 108902__dark_s2.jpg | normal | downy_mildew | 0.9994 | 0.9996 |
| tuning | 108902__dark_s3.jpg | normal | downy_mildew | 0.9984 | 0.9992 |
| tuning | 108902__dark_s4.jpg | normal | downy_mildew | 0.9904 | 0.9954 |
| tuning | 108902__motion_s1.jpg | normal | downy_mildew | 0.9969 | 0.9983 |
| tuning | 108902__motion_s2.jpg | normal | downy_mildew | 0.9954 | 0.9978 |
| tuning | 108902__overexposed_s1.jpg | normal | downy_mildew | 0.9983 | 0.9990 |
| tuning | 108902__overexposed_s2.jpg | normal | downy_mildew | 0.9969 | 0.9981 |
| holdout | 101358__motion_s3.jpg | tungro | downy_mildew | 0.8230 | 0.8889 |
| holdout | 101358__motion_s4.jpg | tungro | downy_mildew | 0.9765 | 0.9853 |

### By pair of classes (both sets, both halves)

| pair of classes | clean photos | hard copies | different source photos | note |
|---|---|---|---|---|
| brown_spot / downy_mildew | 3 | 0 | 3 | too few cases to trust |
| blast / normal | 2 | 4 | 2 | too few cases to trust |
| downy_mildew / tungro | 1 | 2 | 2 | too few cases to trust |
| bacterial_leaf_blight / brown_spot | 2 | 0 | 2 | too few cases to trust |
| bacterial_leaf_blight / tungro | 0 | 2 | 2 | too few cases to trust |
| bacterial_panicle_blight / normal | 2 | 0 | 2 | too few cases to trust |
| blast / downy_mildew | 2 | 0 | 2 | too few cases to trust |
| downy_mildew / hispa | 1 | 1 | 2 | too few cases to trust |
| hispa / normal | 2 | 0 | 2 | too few cases to trust |
| downy_mildew / normal | 1 | 8 | 1 | too few cases to trust |
| bacterial_leaf_streak / brown_spot | 1 | 4 | 1 | too few cases to trust |
| dead_heart / downy_mildew | 0 | 2 | 1 | too few cases to trust |
| bacterial_leaf_blight / downy_mildew | 1 | 0 | 1 | too few cases to trust |
| bacterial_leaf_blight / hispa | 1 | 0 | 1 | too few cases to trust |
| brown_spot / tungro | 1 | 0 | 1 | too few cases to trust |
| normal / tungro | 1 | 0 | 1 | too few cases to trust |

**Possible label problems.** Photos 103798 (labelled tungro, CNN says downy_mildew) and 108705 (labelled normal, CNN says hispa) are listed in `training/leakage_pairs.csv` as near-duplicates of training photos labelled downy_mildew and hispa, exactly what the CNN says. Someone should look at these two photos; no threshold or question can fix a wrong label. Photo 108902 (normal, CNN says downy_mildew at 0.9994) gives 8 of the 23 hard cases alone.

### How the classes and pairs were chosen (tuning half only)

- **Most confused classes for (a):** the class the engine confirmed, wrong with 0 questions at 0.85 on at least 2 different tuning photos (clean and hard together): downy_mildew (5), brown_spot (4), bacterial_panicle_blight (2), normal (2), tungro (2). Each rests on 2 to 5 photos: too few cases to trust. Their threshold, 0.97, was picked with the rule of section 2 from 0.85 to 0.99 (the same with and without the cap).
- **Known confused pairs for (b):** the CNN's top class wrong between the two, at any probability, on at least 3 different tuning photos: brown_spot / downy_mildew (6), hispa / normal (6), normal / tungro (4), bacterial_leaf_blight / hispa (3), bacterial_leaf_blight / tungro (3), bacterial_panicle_blight / normal (3). Also too few cases to trust.
- (b) asks the best question before any decision when the engine's top two diseases are one of these pairs. After it, the normal rules apply; the maximum stays 3.

### Trade-off, hold-out half, mistaken farmer

**Clean**

| set-up | confirmed accuracy | right confirm, all runs | escalated | confident-wrong photos (0 questions) | avg questions | all wrong confirms (runs) |
|---|---|---|---|---|---|---|
| baseline (0.85) | 98.76% (14770 of 14955) | 97.81% (14770 of 15100) | 0.96% (145 of 15100) | 7 of 755 | 0.06 (903 in 15100 runs) | 185 of 15100 |
| (a) 0.97 for 5 classes, 0.85 for the rest | 99.02% (14569 of 14713) | 96.48% (14569 of 15100) | 2.56% (387 of 15100) | 5 of 755 | 0.15 (2314 in 15100 runs) | 144 of 15100 |
| (b) ask first for 6 pairs, 0.85 | 98.91% (14752 of 14914) | 97.70% (14752 of 15100) | 1.23% (186 of 15100) | 5 of 755 | 0.24 (3638 in 15100 runs) | 162 of 15100 |
| 0.95 for all classes (from the sweep) | 99.39% (14606 of 14696) | 96.73% (14606 of 15100) | 2.68% (404 of 15100) | 3 of 755 | 0.15 (2214 in 15100 runs) | 90 of 15100 |
| 0.97 for all classes | 99.52% (14386 of 14455) | 95.27% (14386 of 15100) | 4.27% (645 of 15100) | 2 of 755 | 0.25 (3738 in 15100 runs) | 69 of 15100 |
| 0.97 for all + (b) | 99.62% (14261 of 14315) | 94.44% (14261 of 15100) | 5.20% (785 of 15100) | 1 of 755 | 0.43 (6558 in 15100 runs) | 54 of 15100 |

**Hard**

| set-up | confirmed accuracy | right confirm, all runs | escalated | confident-wrong photos (0 questions) | avg questions | all wrong confirms (runs) |
|---|---|---|---|---|---|---|
| baseline (0.85) | 98.50% (18517 of 18799) | 96.54% (18517 of 19180) | 1.99% (381 of 19180) | 7 of 959 (3 of 150 source photos) | 0.14 (2631 in 19180 runs) | 282 of 19180 |
| (a) 0.97 for 5 classes, 0.85 for the rest | 98.99% (18055 of 18240) | 94.13% (18055 of 19180) | 4.90% (940 of 19180) | 4 of 959 (2 of 150 source photos) | 0.29 (5495 in 19180 runs) | 185 of 19180 |
| (b) ask first for 6 pairs, 0.85 | 98.48% (18475 of 18761) | 96.32% (18475 of 19180) | 2.18% (419 of 19180) | 7 of 959 (3 of 150 source photos) | 0.31 (5963 in 19180 runs) | 286 of 19180 |
| 0.95 for all classes (from the sweep) | 99.16% (18038 of 18190) | 94.05% (18038 of 19180) | 5.16% (990 of 19180) | 4 of 959 (2 of 150 source photos) | 0.31 (5988 in 19180 runs) | 152 of 19180 |
| 0.97 for all classes | 99.28% (17580 of 17708) | 91.66% (17580 of 19180) | 7.67% (1472 of 19180) | 4 of 959 (2 of 150 source photos) | 0.45 (8668 in 19180 runs) | 128 of 19180 |
| 0.97 for all + (b) | 99.27% (17442 of 17570) | 90.94% (17442 of 19180) | 8.39% (1610 of 19180) | 4 of 959 (2 of 150 source photos) | 0.61 (11732 in 19180 runs) | 128 of 19180 |

### Trade-off, hold-out half, honest farmer

**Clean**

| set-up | confirmed accuracy | right confirm, all runs | escalated | confident-wrong photos (0 questions) | avg questions | all wrong confirms (runs) |
|---|---|---|---|---|---|---|
| baseline (0.85) | 98.94% (14817 of 14976) | 98.13% (14817 of 15100) | 0.82% (124 of 15100) | 7 of 755 | 0.06 (863 in 15100 runs) | 159 of 15100 |
| (a) 0.97 for 5 classes, 0.85 for the rest | 99.20% (14693 of 14811) | 97.30% (14693 of 15100) | 1.91% (289 of 15100) | 5 of 755 | 0.14 (2091 in 15100 runs) | 118 of 15100 |
| (b) ask first for 6 pairs, 0.85 | 99.10% (14817 of 14952) | 98.13% (14817 of 15100) | 0.98% (148 of 15100) | 5 of 755 | 0.24 (3554 in 15100 runs) | 135 of 15100 |
| 0.95 for all classes (from the sweep) | 99.49% (14700 of 14775) | 97.35% (14700 of 15100) | 2.15% (325 of 15100) | 3 of 755 | 0.14 (2076 in 15100 runs) | 75 of 15100 |
| 0.97 for all classes | 99.63% (14596 of 14650) | 96.66% (14596 of 15100) | 2.98% (450 of 15100) | 2 of 755 | 0.22 (3352 in 15100 runs) | 54 of 15100 |
| 0.97 for all + (b) | 99.73% (14549 of 14588) | 96.35% (14549 of 15100) | 3.39% (512 of 15100) | 1 of 755 | 0.39 (5949 in 15100 runs) | 39 of 15100 |

**Hard**

| set-up | confirmed accuracy | right confirm, all runs | escalated | confident-wrong photos (0 questions) | avg questions | all wrong confirms (runs) |
|---|---|---|---|---|---|---|
| baseline (0.85) | 98.86% (18668 of 18884) | 97.33% (18668 of 19180) | 1.54% (296 of 19180) | 7 of 959 (3 of 150 source photos) | 0.13 (2477 in 19180 runs) | 216 of 19180 |
| (a) 0.97 for 5 classes, 0.85 for the rest | 99.25% (18340 of 18479) | 95.62% (18340 of 19180) | 3.65% (701 of 19180) | 4 of 959 (2 of 150 source photos) | 0.26 (5020 in 19180 runs) | 139 of 19180 |
| (b) ask first for 6 pairs, 0.85 | 98.85% (18648 of 18865) | 97.23% (18648 of 19180) | 1.64% (315 of 19180) | 7 of 959 (3 of 150 source photos) | 0.30 (5719 in 19180 runs) | 217 of 19180 |
| 0.95 for all classes (from the sweep) | 99.33% (18318 of 18441) | 95.51% (18318 of 19180) | 3.85% (739 of 19180) | 4 of 959 (2 of 150 source photos) | 0.29 (5487 in 19180 runs) | 123 of 19180 |
| 0.97 for all classes | 99.41% (18027 of 18134) | 93.99% (18027 of 19180) | 5.45% (1046 of 19180) | 4 of 959 (2 of 150 source photos) | 0.41 (7873 in 19180 runs) | 107 of 19180 |
| 0.97 for all + (b) | 99.41% (17975 of 18082) | 93.72% (17975 of 19180) | 5.72% (1098 of 19180) | 4 of 959 (2 of 150 source photos) | 0.56 (10683 in 19180 runs) | 107 of 19180 |

### What happens to the baseline's confident-wrong photos

"Confident-wrong photos (0 questions)" can fall under (b) only because a question was asked, even if the answer stays wrong. So this table follows the same 7 clean photos and 7 hard copies (3 source photos) of the hold-out half, 140 runs each. **Too few cases to trust.**

| set | set-up | still confirmed wrong | now right | escalated |
|---|---|---|---|---|
| clean | (a) 0.97 for 5 classes, 0.85 for the rest | 77.9% (109 of 140) | 4.3% (6 of 140) | 17.9% (25 of 140) |
| clean | (b) ask first for 6 pairs, 0.85 | 83.6% (117 of 140) | 4.3% (6 of 140) | 12.1% (17 of 140) |
| clean | 0.97 for all classes | 42.9% (60 of 140) | 5.7% (8 of 140) | 51.4% (72 of 140) |
| clean | 0.97 for all + (b) | 32.1% (45 of 140) | 5.7% (8 of 140) | 62.1% (87 of 140) |
| hard | (a) 0.97 for 5 classes, 0.85 for the rest | 67.9% (95 of 140) | 9.3% (13 of 140) | 22.9% (32 of 140) |
| hard | (b) ask first for 6 pairs, 0.85 | 100.0% (140 of 140) | 0.0% (0 of 140) | 0.0% (0 of 140) |
| hard | 0.97 for all classes | 67.9% (95 of 140) | 6.4% (9 of 140) | 25.7% (36 of 140) |
| hard | 0.97 for all + (b) | 67.9% (95 of 140) | 6.4% (9 of 140) | 25.7% (36 of 140) |

- **(a) keep OFF.** It helps, but 0.95 for all classes gives higher accuracy at nearly the same escalation, without a list of classes that rests on 2 to 5 photos each.
- **(b) keep OFF.** Its pair list misses most of these photos: a question was asked on 2 of the 7 clean photos and on none of the 7 hard copies. On those 2 photos it avoided the wrong confirmation in 23 of 40 runs (too few cases to trust), so asking can help when the pair is known, but we cannot know the right pairs from so few errors. On the hard set all wrong confirms went from 282 to 286 of 19180 runs.
- Even 0.97 for all classes leaves 2 clean photos and 4 hard copies confidently wrong. The CNN gives them 0.97 or more, so this needs better training data or labels, not a threshold.

## 4. Inconsistency in simulation_v1.md

Its summary says 0.15 questions per hard case, next to a sentence about the honest farmer. Its own table says 0.14 for the honest farmer; 0.15 is the mistaken farmer's row. The clean value (0.06) is right for both. This is minor and changes no conclusion. The file was not edited.

## 5. Tests

- `c5_baseline_holdout.csv` was saved **before** `engine/engine.py` was changed: 10284 runs (hold-out half, clean and hard, honest and mistaken farmer, 3 repeats, default settings). `engine/tests/test_c5.py` re-runs them with the options off and compares every decision, reason, disease, probability and question.
- Other tests: both options when on, the maximum of 3 questions, bad config values, and that no photo or duplicate group is in both halves.

Repeat the runs: `python -m engine.sim.c5 choose`, then `evaluate`, then `questions`.

## Recommendation

1. **Set confirm_threshold to 0.97**; keep max_questions 3, min_info_gain_bits 0.02 and ood_max_prob 0.40. This is a team decision because of the extra expert cases: hold-out escalation is 4.3% (645 of 15100) on clean and 7.7% (1472 of 19180) on hard photos. If that is too many, use 0.95 (2.7% (404 of 15100) and 5.2% (990 of 19180)).
2. **Keep options (a) and (b) off.**
3. **Remove no question.** Ask Sulfa to review q_husk_colour and q_leaf_colour.
4. **Look at photos 103798 and 108705** for wrong labels, and test the OOD cut-off with photos that are not rice leaves.
5. **Check all of this again with real farmers' photos** before trusting the exact numbers.

## v1.0 vs v1.1

Added on Day 13. The sections above were not changed.

- **v1.0** = threshold 0.85. The engine then wrote the label `krishimitra-engine-0.2`; the label "1.0" was never used.
- **v1.1** = threshold **0.97, PROVISIONAL** (the team has not finalised it). Only `confirm_threshold` changes. In both: at most 3 questions, 0.02 bits, OOD 0.40, options (a) and (b) off.
- Hold-out half of the C5 split (seed 2026), farmer and stage seed 42, 20 repeats per photo and farmer.

| photos | farmer | engine | confirmed answers that are right | escalated | average questions | confident-wrong photos (0 questions) |
|---|---|---|---|---|---|---|
| clean | honest | v1.0 | 98.94% (14817 of 14976) | 0.82% (124 of 15100) | 0.06 (863 in 15100 runs) | 7 of 755 |
| clean | honest | v1.1 | 99.63% (14596 of 14650) | 2.98% (450 of 15100) | 0.22 (3352 in 15100 runs) | 2 of 755 |
| clean | mistaken | v1.0 | 98.76% (14770 of 14955) | 0.96% (145 of 15100) | 0.06 (903 in 15100 runs) | 7 of 755 |
| clean | mistaken | v1.1 | 99.52% (14386 of 14455) | 4.27% (645 of 15100) | 0.25 (3738 in 15100 runs) | 2 of 755 |
| hard | honest | v1.0 | 98.86% (18668 of 18884) | 1.54% (296 of 19180) | 0.13 (2477 in 19180 runs) | 7 of 959 |
| hard | honest | v1.1 | 99.41% (18027 of 18134) | 5.45% (1046 of 19180) | 0.41 (7873 in 19180 runs) | 4 of 959 |
| hard | mistaken | v1.0 | 98.50% (18517 of 18799) | 1.99% (381 of 19180) | 0.14 (2631 in 19180 runs) | 7 of 959 |
| hard | mistaken | v1.1 | 99.28% (17580 of 17708) | 7.67% (1472 of 19180) | 0.45 (8668 in 19180 runs) | 4 of 959 |

- **Result:** v1.1 confirms fewer wrong answers, but sends more cases to an expert and asks more questions.
- **Confident-wrong** = confirmed as the wrong disease with 0 questions. The hard set counts damaged copies: the 7 copies come from 3 photos and the 4 copies from 2 photos. **Too few cases to trust** as exact rates.
- **The hold-out half is not fresh data.** Earlier reports already showed results on it, including these two settings. All 8 rows are identical to the C5 run (`c5_sweep.csv`), so this confirms v1.1 behaves as planned; it is not new evidence for 0.97.
- **Not real farmers' photos.** The numbers use real CNN outputs on dataset photos, script-damaged copies of them, and simulated farmer answers.
- The live app stays at 0.85 until `backend/app/engine_config.yaml` is changed.

Repeat: `python -m engine.sim.v1_1`. Counts: `v1_1_results.json`. The threshold is set in `engine/config/recommended_thresholds.yaml`.
