# Message for Sulfa (B): question check, task C5

Hi Sulfa, I checked all 15 questions for useless ones. **Result: remove none, fix two (q_husk_colour, q_leaf_colour), keep the rest.** I changed nothing in `knowledge/`; these are proposals for you to decide.

How to read the numbers: simulated honest farmer, confirm threshold 0.85, 20 repeats per photo, all 1514 clean photos and 1929 hard copies of 300 of them. "Right belief" = the engine's top disease is the true one, just before vs just after the question. "With vs without" = the same cases run again with the question left out. The farmer's answers are drawn from your own table, so this cannot show that the table is right, only how it behaves.

- **Never asked at all:** none.
- **Average information gain below 0.05 bits:** none. The lowest is 0.242 bits (q_plant_height, hard photos, 13 asks).
- **Accuracy drops after the question:** three, on one path each.

**1. q_husk_colour: FIX (keep it).**
- Clean photos: right belief 85.7% (66 of 77) -> 77.9% (60 of 77), from only 8 photos, so too few cases to trust. No photo: it improves, 24.2% (550 of 2277) -> 37.5% (854 of 2277), 618 photos.
- The real problem is wrong confirmations with no photo: with vs without the question, 136 vs 15 of 2277 cases are confirmed wrongly (and 531 vs 281 of 2277 correctly).
- Cause: for bacterial_panicle_blight "two_colours" is `always`, for all 9 other classes `rarely`, mostly with the note "NOT DESCRIBED". One "two_colours" answer is then almost proof. At least 131 of the 136 wrong cases are other diseases confirmed as bacterial_panicle_blight after "two_colours" (blast 38, brown_spot 35, tungro 20).
- Please check: can blast or brown_spot also give two-coloured husks? If yes, raise `two_colours` from `rarely` to `sometimes` for them. Is `always` right for bacterial_panicle_blight, or `often`?
- Change a level only if a source in sources/ supports it. If there is no source, keep it as an assumption marked for expert review; do not change it to improve simulation numbers, because the simulation uses the same table.

**2. q_leaf_colour: FIX (keep it).**
- No photo: right belief 79.0% (6098 of 7720) -> 77.0% (5942 of 7720), 1114 photos. Right confirmations do not change: 3790 vs 3790 of 7720. Wrong ones go down with it: 161 vs 210 of 7720. With a photo the belief improves.
- Main wrong moves: blast to bacterial_panicle_blight after "green" (148 times), brown_spot to bacterial_panicle_blight after "green" (135), normal to dead_heart after "yellow_orange" (170).
- Please check: brown_spot has "brown" = `rarely` ("NOT DESCRIBED") but "yellow_orange" = `sometimes`; blast "green" = `sometimes` is a judgment. The normal to dead_heart moves come from rare healthy-plant answers and need no change.
- Change a level only if a source in sources/ supports it. If there is no source, keep it as an assumption marked for expert review; do not change it to improve simulation numbers, because the simulation uses the same table.

**3. q_shoot_pull: KEEP, no change needed.**
- No photo: right belief 73.8% (1609 of 2181) -> 72.6% (1584 of 2181), 488 photos. But it helps the final result: right confirmations 1538 vs 1299 of 2181 with vs without.
- The drop is dead_heart to bacterial_leaf_blight after "not_easy" (66 times): the farmer gives the answer you marked `rarely` for dead_heart. That is expected.

**Rarely asked: KEEP all three, too little data to judge.**
- q_grain_head: 2 asks on clean (1 photo) and 2 on hard (2 photos), never without a photo. At the new threshold 0.97 it is asked more: 30 (3 photos), 15 (7 photos) and 667 (170 photos).
- q_plant_height: 8 asks on clean (4 photos), 13 on hard (6 photos), never without a photo.
- q_white_marks: never asked without a photo, but useful with one: 48.0% (254 of 529) -> 78.6% (416 of 529) on hard photos (42 photos).

**For me, not for you.** Without a photo, q_lesion_shape and q_grain_look lower the number of right confirmations (with vs without: 882 vs 1482 of 17718; 109 vs 296 of 2677), although each raises the belief when asked. The engine picks one question at a time and has only 3, so a good question can push out a better pair. With a photo both help. I will look at this in the engine; do not change those rows for it.

If you change a level, tell me and I will run the check again. Full tables: `engine/reports/c5_report.md`, section 1.
