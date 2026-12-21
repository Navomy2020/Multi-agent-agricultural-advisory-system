# Simulation report v1 (member C, engine)

Generated 2026-12-21 by `python -m engine.sim.report_v1` (seed 42, 20 repeats per image and farmer). Engine: `engine/engine.py` (the only engine on `main`), default `EngineConfig` (confirm at 0.85, at most 3 questions). Knowledge: `knowledge/likelihoods.csv`.

## Summary

<!-- summary -->
The CNN is already right on 97.4% of clean photos and 95.7% of the hard (synthetic) photos, so the engine rarely asks anything (0.06 and 0.15 questions per case); with an honest farmer the questions add only about half a point, and with an unsure or mistaken farmer they add nothing or lose up to 0.4 points because some cases are escalated instead of diagnosed. The +10 points goal is NOT met on any of the five confused pairs for the full set of cases; on the few cases that did get a question it is met only for downy_mildew / brown_spot on clean photos (8 images), and several pairs get worse, mainly because the engine escalates instead of confirming. Without a photo the engine escalates about 73% of the time (honest farmer) and 87% (unsure), and only 25.8% of cases end in a correct confirmation (honest farmer), so it cannot yet replace the CNN, and all of this rests on answers simulated from the same table, with no expert review and with synthetic rather than real phone photos.
<!-- /summary -->

## How to read the numbers

- **Two sets, never mixed.** *Clean* = the 1514 photos of `training/preds_test.csv`. *Hard photos* = 1929 synthetic copies (motion blur, Gaussian blur, dark, overexposed) that still pass `backend/app/ml/gate.py`; the CNN was run on them with `engine/scripts/hard_photo_preds.py` (`engine/reports/preds_hard.csv`).
- **Farmers** (simulated): *honest* answers from the table; *unsure* says "not sure" 30% of the time; *mistaken* gives a wrong option 20% of the time.
- **An escalation is not a diagnosis.** *After questions top-1* = share of all runs that ended in a Confirm of the true disease. An escalated run counts as a miss there and has its own column. *CNN alone* = the CNN's top class over the same runs. *Confirmed correct* = of the runs that were confirmed, the share that were right. *Confirmed wrong, 0 questions* = the CNN alone was confident (at or above 0.85), no question was asked, and it was wrong.
- A **pair**'s cases are the runs whose true disease AND CNN top class are both in the pair. Before = CNN alone on those runs; after = confirmed-and-right on those runs. Target: +10 points. Because the CNN is already right on most of these runs, the **headroom** (100 minus before) is small, so +10 points is only reachable on the *questioned* cases: the runs where the CNN was not confident and the engine asked at least one question. Both views are shown; the chart uses the questioned view.
- T is never applied here; both CSVs already hold the temperature-scaled probabilities. `ood=False` for every image (the gate verdict is not in the CSVs). The crop stage of each image is drawn at random (panicle blight: reproductive or ripening).

## 1. Overall

### Clean set

| farmer | images | runs | CNN alone top-1 | after questions top-1 | change (points) | escalated | confirmed correct | confirmed wrong, 0 questions | avg questions |
|---|---|---|---|---|---|---|---|---|---|
| honest | 1514 | 30280 | 97.4% | 97.8% | +0.5 | 0.7% | 98.5% | 420 (1.4%) | 0.06 |
| unsure | 1514 | 30280 | 97.4% | 97.4% | +0.0 | 1.1% | 98.5% | 420 (1.4%) | 0.07 |
| mistaken | 1514 | 30280 | 97.4% | 97.4% | -0.0 | 0.9% | 98.2% | 420 (1.4%) | 0.06 |
### Hard set

| farmer | images | runs | CNN alone top-1 | after questions top-1 | change (points) | escalated | confirmed correct | confirmed wrong, 0 questions | avg questions |
|---|---|---|---|---|---|---|---|---|---|
| honest | 1929 | 38580 | 95.7% | 96.4% | +0.7 | 2.0% | 98.3% | 460 (1.2%) | 0.14 |
| unsure | 1929 | 38580 | 95.7% | 95.6% | -0.1 | 2.9% | 98.4% | 460 (1.2%) | 0.17 |
| mistaken | 1929 | 38580 | 95.7% | 95.6% | -0.1 | 2.4% | 97.9% | 460 (1.2%) | 0.15 |

## 2. Confused pairs: before vs after

![accuracy before vs after per confused pair](simulation_v1_pairs.png)

The chart shows the *questioned* columns of the tables, all three farmers (grey = CNN alone on those same runs). A zero bar means no cases.

### Clean set

| farmer | pair | images | before (CNN alone) | after questions | change (points) | headroom (points) | +10 points | questioned images | questioned: before | questioned: after | questioned: change | questioned: +10 points |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| honest | tungro / blast | 403 | 98.3% | 98.3% | +0.0 | 1.7 | **NOT met** | 17 | 58.8% | 58.8% | +0.0 | **NOT met** |
| honest | downy_mildew / brown_spot | 223 | 97.3% | 98.0% | +0.7 | 2.7 | **NOT met** | 8 | 62.5% | 81.9% | +19.4 | **met** |
| honest | bacterial_panicle_blight / normal | 305 | 99.0% | 99.2% | +0.2 | 1.0 | **NOT met** | 12 | 91.7% | 97.5% | +5.8 | **NOT met** |
| honest | downy_mildew / blast | 327 | 99.1% | 99.0% | -0.1 | 0.9 | **NOT met** | 9 | 88.9% | 86.7% | -2.2 | **NOT met** |
| honest | normal / tungro | 408 | 99.3% | 99.4% | +0.1 | 0.7 | **NOT met** | 17 | 88.2% | 90.9% | +2.6 | **NOT met** |
| unsure | tungro / blast | 403 | 98.3% | 97.8% | -0.5 | 1.7 | **NOT met** | 17 | 58.8% | 47.9% | -10.9 | **NOT met** |
| unsure | downy_mildew / brown_spot | 223 | 97.3% | 97.5% | +0.2 | 2.7 | **NOT met** | 8 | 62.5% | 68.8% | +6.2 | **NOT met** |
| unsure | bacterial_panicle_blight / normal | 305 | 99.0% | 98.6% | -0.4 | 1.0 | **NOT met** | 12 | 91.7% | 81.2% | -10.4 | **NOT met** |
| unsure | downy_mildew / blast | 327 | 99.1% | 98.8% | -0.3 | 0.9 | **NOT met** | 9 | 88.9% | 77.8% | -11.1 | **NOT met** |
| unsure | normal / tungro | 408 | 99.3% | 98.8% | -0.5 | 0.7 | **NOT met** | 17 | 88.2% | 76.2% | -12.1 | **NOT met** |
| mistaken | tungro / blast | 403 | 98.3% | 97.9% | -0.3 | 1.7 | **NOT met** | 17 | 58.8% | 50.9% | -7.9 | **NOT met** |
| mistaken | downy_mildew / brown_spot | 223 | 97.3% | 97.4% | +0.0 | 2.7 | **NOT met** | 8 | 62.5% | 63.7% | +1.2 | **NOT met** |
| mistaken | bacterial_panicle_blight / normal | 305 | 99.0% | 98.6% | -0.4 | 1.0 | **NOT met** | 12 | 91.7% | 81.2% | -10.4 | **NOT met** |
| mistaken | downy_mildew / blast | 327 | 99.1% | 98.7% | -0.3 | 0.9 | **NOT met** | 9 | 88.9% | 76.7% | -12.2 | **NOT met** |
| mistaken | normal / tungro | 408 | 99.3% | 98.7% | -0.6 | 0.7 | **NOT met** | 17 | 88.2% | 74.7% | -13.5 | **NOT met** |
### Hard set

| farmer | pair | images | before (CNN alone) | after questions | change (points) | headroom (points) | +10 points | questioned images | questioned: before | questioned: after | questioned: change | questioned: +10 points |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| honest | tungro / blast | 561 | 97.9% | 97.8% | -0.1 | 2.1 | **NOT met** | 33 | 63.6% | 62.1% | -1.5 | **NOT met** |
| honest | downy_mildew / brown_spot | 234 | 99.6% | 99.5% | -0.1 | 0.4 | **NOT met** | 11 | 90.9% | 89.5% | -1.4 | **NOT met** |
| honest | bacterial_panicle_blight / normal | 449 | 100.0% | 99.2% | -0.8 | 0.0 | **NOT met** | 29 | 100.0% | 87.2% | -12.8 | **NOT met** |
| honest | downy_mildew / blast | 389 | 98.7% | 99.1% | +0.4 | 1.3 | **NOT met** | 20 | 75.0% | 83.0% | +8.0 | **NOT met** |
| honest | normal / tungro | 651 | 99.1% | 99.0% | -0.1 | 0.9 | **NOT met** | 45 | 86.7% | 85.4% | -1.2 | **NOT met** |
| unsure | tungro / blast | 561 | 97.9% | 97.4% | -0.4 | 2.1 | **NOT met** | 33 | 63.6% | 56.4% | -7.3 | **NOT met** |
| unsure | downy_mildew / brown_spot | 234 | 99.6% | 98.8% | -0.8 | 0.4 | **NOT met** | 11 | 90.9% | 74.1% | -16.8 | **NOT met** |
| unsure | bacterial_panicle_blight / normal | 449 | 100.0% | 98.4% | -1.6 | 0.0 | **NOT met** | 29 | 100.0% | 75.7% | -24.3 | **NOT met** |
| unsure | downy_mildew / blast | 389 | 98.7% | 98.7% | -0.1 | 1.3 | **NOT met** | 20 | 75.0% | 74.0% | -1.0 | **NOT met** |
| unsure | normal / tungro | 651 | 99.1% | 98.2% | -0.9 | 0.9 | **NOT met** | 45 | 86.7% | 74.2% | -12.4 | **NOT met** |
| mistaken | tungro / blast | 561 | 97.9% | 97.3% | -0.5 | 2.1 | **NOT met** | 33 | 63.6% | 54.8% | -8.8 | **NOT met** |
| mistaken | downy_mildew / brown_spot | 234 | 99.6% | 98.7% | -0.9 | 0.4 | **NOT met** | 11 | 90.9% | 71.4% | -19.5 | **NOT met** |
| mistaken | bacterial_panicle_blight / normal | 449 | 100.0% | 98.4% | -1.6 | 0.0 | **NOT met** | 29 | 100.0% | 75.0% | -25.0 | **NOT met** |
| mistaken | downy_mildew / blast | 389 | 98.7% | 98.5% | -0.2 | 1.3 | **NOT met** | 20 | 75.0% | 70.8% | -4.2 | **NOT met** |
| mistaken | normal / tungro | 651 | 99.1% | 98.2% | -0.9 | 0.9 | **NOT met** | 45 | 86.7% | 74.0% | -12.7 | **NOT met** |

## 3. Questions

Information gain is the expected gain in bits when the question was chosen. "Top-1 before -> after it" is the share of those asks after which the belief's top class was the true one, measured on the belief alone (before the stop rules). Accuracy flags use the honest farmer, so farmer mistakes do not look like bad questions.

Questions asked in no run at all (any farmer, any path, either set): none.

### Clean set, with photo, honest farmer

| question | times asked | avg information gain (bits) | top-1 before -> after it | change (points) | flag | suggested action for B |
|---|---|---|---|---|---|---|
| q_lesion_shape | 439 | 0.501 | 42.1% -> 73.1% | +31.0 |  |  |
| q_lesion_location | 258 | 0.434 | 79.5% -> 83.3% | +3.9 |  |  |
| q_spots_or_yellowing | 190 | 0.396 | 54.7% -> 80.5% | +25.8 |  |  |
| q_head_look | 157 | 0.435 | 38.9% -> 66.9% | +28.0 |  |  |
| q_insects_seen | 124 | 0.479 | 43.5% -> 46.0% | +2.4 |  |  |
| q_grain_look | 109 | 0.422 | 57.8% -> 83.5% | +25.7 |  |  |
| q_leaf_colour | 92 | 0.298 | 53.3% -> 73.9% | +20.7 |  |  |
| q_white_marks | 88 | 0.445 | 54.5% -> 87.5% | +33.0 |  |  |
| q_husk_colour | 77 | 0.554 | 85.7% -> 77.9% | -7.8 | ACCURACY DROPS | Belief moves the wrong way; most common: bacterial_panicle_blight -> dead_heart (3x), normal -> bacterial_panicle_blight (2x). Review this question's likelihood rows for those diseases (an option level that favours the wrong one). |
| q_spot_centre | 61 | 0.403 | 59.0% -> 82.0% | +23.0 |  |  |
| q_shoot_number | 52 | 0.344 | 84.6% -> 84.6% | +0.0 |  |  |
| q_yellow_start | 48 | 0.260 | 27.1% -> 37.5% | +10.4 |  |  |
| q_shoot_pull | 21 | 0.519 | 100.0% -> 100.0% | +0.0 |  |  |
| q_plant_height | 8 | 0.316 | 50.0% -> 87.5% | +37.5 |  |  |
| q_grain_head | 2 | 0.269 | 100.0% -> 100.0% | +0.0 |  |  |
### Hard photos, with photo, honest farmer

| question | times asked | avg information gain (bits) | top-1 before -> after it | change (points) | flag | suggested action for B |
|---|---|---|---|---|---|---|
| q_lesion_location | 1098 | 0.508 | 71.5% -> 74.6% | +3.1 |  |  |
| q_lesion_shape | 850 | 0.421 | 48.0% -> 58.8% | +10.8 |  |  |
| q_spots_or_yellowing | 618 | 0.368 | 40.6% -> 68.6% | +28.0 |  |  |
| q_insects_seen | 553 | 0.435 | 50.6% -> 69.8% | +19.2 |  |  |
| q_white_marks | 529 | 0.449 | 48.0% -> 78.6% | +30.6 |  |  |
| q_yellow_start | 432 | 0.285 | 69.9% -> 71.3% | +1.4 |  |  |
| q_grain_look | 355 | 0.455 | 58.3% -> 73.5% | +15.2 |  |  |
| q_head_look | 355 | 0.419 | 49.6% -> 72.4% | +22.8 |  |  |
| q_leaf_colour | 355 | 0.297 | 66.2% -> 73.2% | +7.0 |  |  |
| q_shoot_number | 235 | 0.348 | 45.1% -> 50.6% | +5.5 |  |  |
| q_spot_centre | 88 | 0.348 | 59.1% -> 65.9% | +6.8 |  |  |
| q_husk_colour | 77 | 0.478 | 59.7% -> 62.3% | +2.6 |  |  |
| q_shoot_pull | 26 | 0.541 | 84.6% -> 84.6% | +0.0 |  |  |
| q_plant_height | 13 | 0.242 | 38.5% -> 46.2% | +7.7 |  |  |
| q_grain_head | 2 | 0.304 | 50.0% -> 50.0% | +0.0 |  |  |
### Symptom-only path, honest farmer

| question | times asked | avg information gain (bits) | top-1 before -> after it | change (points) | flag | suggested action for B |
|---|---|---|---|---|---|---|
| q_lesion_location | 30280 | 0.602 | 4.6% -> 35.6% | +31.0 |  |  |
| q_lesion_shape | 17718 | 0.527 | 13.5% -> 37.8% | +24.3 |  |  |
| q_leaf_colour | 7720 | 0.313 | 79.0% -> 77.0% | -2.0 | ACCURACY DROPS | Belief moves the wrong way; most common: normal -> dead_heart (170x), blast -> bacterial_panicle_blight (148x). Review this question's likelihood rows for those diseases (an option level that favours the wrong one). |
| q_spots_or_yellowing | 5615 | 0.321 | 78.8% -> 79.0% | +0.1 |  |  |
| q_yellow_start | 5470 | 0.501 | 47.4% -> 54.9% | +7.4 |  |  |
| q_insects_seen | 5100 | 0.489 | 13.6% -> 60.8% | +47.2 |  |  |
| q_head_look | 4975 | 0.527 | 40.7% -> 50.5% | +9.8 |  |  |
| q_grain_look | 2677 | 0.481 | 49.8% -> 56.4% | +6.6 |  |  |
| q_husk_colour | 2277 | 0.584 | 24.2% -> 37.5% | +13.4 |  |  |
| q_shoot_pull | 2181 | 0.614 | 73.8% -> 72.6% | -1.1 | ACCURACY DROPS | Belief moves the wrong way; most common: dead_heart -> bacterial_leaf_blight (66x), dead_heart -> downy_mildew (5x). Review this question's likelihood rows for those diseases (an option level that favours the wrong one). |
| q_shoot_number | 2073 | 0.416 | 18.9% -> 34.2% | +15.3 |  |  |
| q_spot_centre | 1281 | 0.336 | 52.1% -> 57.3% | +5.2 |  |  |
| q_grain_head | 0 | - | - | - | not asked in this set |  |
| q_plant_height | 0 | - | - | - | not asked in this set |  |
| q_white_marks | 0 | - | - | - | not asked in this set |  |

## 4. Symptom-only path (no CNN)

The belief starts from the context prior only; labels and stages are those of the clean set.

| farmer | runs | top-1 (confirmed and right) | escalated | confirmed correct | avg questions |
|---|---|---|---|---|---|
| honest | 30280 | 25.8% | 72.8% | 94.8% | 2.89 |
| unsure | 30280 | 12.1% | 87.1% | 93.6% | 2.95 |
| mistaken | 30280 | 16.3% | 79.4% | 79.1% | 2.90 |

## 5. Limitations

1. **The simulated answers come from the same likelihood table the engine uses.** This shows whether the questions work IF the table is right. It cannot show that the table is right.
2. **No expert has reviewed the table.** Levels are B's drafts.
3. **The hard photos are synthetic**: script-made blur, darkness and overexposure of the clean test photos. They are not real phone photos taken in a field, and they come from only the 300 clean photos used to tune the gate.
4. The same clean photos were used to tune the gate, and the test photos come from the same dataset as the training photos. The CNN will probably be weaker in the field.
5. Only the images the CNN is unsure about reach a question, so pair and question rows can rest on few images (the images column shows how many). Repeats vary the answers, not the images.
6. Crop stages are drawn at random and the stage cut-offs (20, 55, 90 days) are placeholders. The context prior is flat and the season is always virippu.
7. Unsure 30% and mistaken 20% are assumptions, not measurements. Mistakes are random; real ones may lean one way.
