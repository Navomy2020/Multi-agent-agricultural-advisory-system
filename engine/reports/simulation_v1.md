# Simulation report v1 (member C, engine)

Generated 2026-12-19 by `python -m engine.sim.report_v1` (seed 42, 20 repeats per image and farmer). Engine: `engine/engine.py` (the only engine on `main`), default `EngineConfig` (confirm at 0.85, at most 3 questions). Knowledge: `knowledge/likelihoods.csv`.

## Summary

<!-- summary -->
The CNN is already right on 97.4% of clean photos and 95.7% of the hard (synthetic) photos, so the engine rarely asks anything (0.06 and 0.15 questions per case); with an honest farmer the questions add only about half a point, and with an unsure or mistaken farmer they add nothing or lose up to 0.4 points because some cases are escalated instead of diagnosed. The +10 points goal is NOT met on any of the five confused pairs for the full set of cases; on the few cases that did get a question it is met only for downy_mildew / brown_spot on clean photos (8 images), and several pairs get worse, mainly because the engine escalates instead of confirming. Without a photo the engine escalates about 80% of the time (honest farmer) and 90% (unsure), so it cannot yet replace the CNN, and all of this rests on answers simulated from the same table, with no expert review and with synthetic rather than real phone photos.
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
| unsure | 1514 | 30280 | 97.4% | 97.3% | -0.0 | 1.2% | 98.5% | 420 (1.4%) | 0.07 |
| mistaken | 1514 | 30280 | 97.4% | 97.4% | +0.0 | 0.9% | 98.3% | 420 (1.4%) | 0.06 |
### Hard set

| farmer | images | runs | CNN alone top-1 | after questions top-1 | change (points) | escalated | confirmed correct | confirmed wrong, 0 questions | avg questions |
|---|---|---|---|---|---|---|---|---|---|
| honest | 1929 | 38580 | 95.7% | 96.3% | +0.6 | 2.1% | 98.3% | 460 (1.2%) | 0.15 |
| unsure | 1929 | 38580 | 95.7% | 95.3% | -0.4 | 3.1% | 98.4% | 460 (1.2%) | 0.17 |
| mistaken | 1929 | 38580 | 95.7% | 95.5% | -0.2 | 2.5% | 97.9% | 460 (1.2%) | 0.16 |

## 2. Confused pairs: before vs after

![accuracy before vs after per confused pair](simulation_v1_pairs.png)

The chart shows the *questioned* columns of the tables, all three farmers (grey = CNN alone on those same runs). A zero bar means no cases.

### Clean set

| farmer | pair | images | before (CNN alone) | after questions | change (points) | headroom (points) | +10 points | questioned images | questioned: before | questioned: after | questioned: change | questioned: +10 points |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| honest | tungro / blast | 403 | 98.3% | 98.3% | +0.0 | 1.7 | **NOT met** | 17 | 58.8% | 58.8% | +0.0 | **NOT met** |
| honest | downy_mildew / brown_spot | 223 | 97.3% | 98.3% | +1.0 | 2.7 | **NOT met** | 8 | 62.5% | 90.6% | +28.1 | **met** |
| honest | bacterial_panicle_blight / normal | 305 | 99.0% | 99.0% | -0.0 | 1.0 | **NOT met** | 12 | 91.7% | 90.4% | -1.2 | **NOT met** |
| honest | downy_mildew / blast | 327 | 99.1% | 99.0% | -0.0 | 0.9 | **NOT met** | 9 | 88.9% | 87.2% | -1.7 | **NOT met** |
| honest | normal / tungro | 408 | 99.3% | 99.2% | -0.1 | 0.7 | **NOT met** | 17 | 88.2% | 86.8% | -1.5 | **NOT met** |
| unsure | tungro / blast | 403 | 98.3% | 97.8% | -0.4 | 1.7 | **NOT met** | 17 | 58.8% | 48.2% | -10.6 | **NOT met** |
| unsure | downy_mildew / brown_spot | 223 | 97.3% | 97.6% | +0.2 | 2.7 | **NOT met** | 8 | 62.5% | 69.4% | +6.9 | **NOT met** |
| unsure | bacterial_panicle_blight / normal | 305 | 99.0% | 98.4% | -0.7 | 1.0 | **NOT met** | 12 | 91.7% | 75.0% | -16.7 | **NOT met** |
| unsure | downy_mildew / blast | 327 | 99.1% | 98.8% | -0.3 | 0.9 | **NOT met** | 9 | 88.9% | 78.9% | -10.0 | **NOT met** |
| unsure | normal / tungro | 408 | 99.3% | 98.6% | -0.7 | 0.7 | **NOT met** | 17 | 88.2% | 71.8% | -16.5 | **NOT met** |
| mistaken | tungro / blast | 403 | 98.3% | 97.9% | -0.3 | 1.7 | **NOT met** | 17 | 58.8% | 50.9% | -7.9 | **NOT met** |
| mistaken | downy_mildew / brown_spot | 223 | 97.3% | 97.7% | +0.4 | 2.7 | **NOT met** | 8 | 62.5% | 72.5% | +10.0 | **met** |
| mistaken | bacterial_panicle_blight / normal | 305 | 99.0% | 98.4% | -0.6 | 1.0 | **NOT met** | 12 | 91.7% | 77.1% | -14.6 | **NOT met** |
| mistaken | downy_mildew / blast | 327 | 99.1% | 98.8% | -0.3 | 0.9 | **NOT met** | 9 | 88.9% | 77.8% | -11.1 | **NOT met** |
| mistaken | normal / tungro | 408 | 99.3% | 98.6% | -0.6 | 0.7 | **NOT met** | 17 | 88.2% | 73.2% | -15.0 | **NOT met** |
### Hard set

| farmer | pair | images | before (CNN alone) | after questions | change (points) | headroom (points) | +10 points | questioned images | questioned: before | questioned: after | questioned: change | questioned: +10 points |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| honest | tungro / blast | 561 | 97.9% | 97.9% | +0.0 | 2.1 | **NOT met** | 33 | 63.6% | 64.2% | +0.6 | **NOT met** |
| honest | downy_mildew / brown_spot | 234 | 99.6% | 99.5% | -0.1 | 0.4 | **NOT met** | 11 | 90.9% | 89.1% | -1.8 | **NOT met** |
| honest | bacterial_panicle_blight / normal | 449 | 100.0% | 98.8% | -1.2 | 0.0 | **NOT met** | 29 | 100.0% | 81.2% | -18.8 | **NOT met** |
| honest | downy_mildew / blast | 389 | 98.7% | 99.1% | +0.4 | 1.3 | **NOT met** | 20 | 75.0% | 82.8% | +7.8 | **NOT met** |
| honest | normal / tungro | 651 | 99.1% | 98.7% | -0.4 | 0.9 | **NOT met** | 45 | 86.7% | 80.6% | -6.1 | **NOT met** |
| unsure | tungro / blast | 561 | 97.9% | 97.5% | -0.4 | 2.1 | **NOT met** | 33 | 63.6% | 57.0% | -6.7 | **NOT met** |
| unsure | downy_mildew / brown_spot | 234 | 99.6% | 98.8% | -0.7 | 0.4 | **NOT met** | 11 | 90.9% | 75.5% | -15.5 | **NOT met** |
| unsure | bacterial_panicle_blight / normal | 449 | 100.0% | 97.9% | -2.1 | 0.0 | **NOT met** | 29 | 100.0% | 68.1% | -31.9 | **NOT met** |
| unsure | downy_mildew / blast | 389 | 98.7% | 98.7% | -0.0 | 1.3 | **NOT met** | 20 | 75.0% | 74.2% | -0.7 | **NOT met** |
| unsure | normal / tungro | 651 | 99.1% | 97.7% | -1.4 | 0.9 | **NOT met** | 45 | 86.7% | 67.1% | -19.6 | **NOT met** |
| mistaken | tungro / blast | 561 | 97.9% | 97.4% | -0.5 | 2.1 | **NOT met** | 33 | 63.6% | 55.6% | -8.0 | **NOT met** |
| mistaken | downy_mildew / brown_spot | 234 | 99.6% | 98.7% | -0.9 | 0.4 | **NOT met** | 11 | 90.9% | 72.7% | -18.2 | **NOT met** |
| mistaken | bacterial_panicle_blight / normal | 449 | 100.0% | 97.9% | -2.1 | 0.0 | **NOT met** | 29 | 100.0% | 67.8% | -32.2 | **NOT met** |
| mistaken | downy_mildew / blast | 389 | 98.7% | 98.5% | -0.2 | 1.3 | **NOT met** | 20 | 75.0% | 71.5% | -3.5 | **NOT met** |
| mistaken | normal / tungro | 651 | 99.1% | 97.8% | -1.3 | 0.9 | **NOT met** | 45 | 86.7% | 68.6% | -18.1 | **NOT met** |

## 3. Questions

Information gain is the expected gain in bits when the question was chosen. "Top-1 before -> after it" is the share of those asks after which the belief's top class was the true one, measured on the belief alone (before the stop rules). Accuracy flags use the honest farmer, so farmer mistakes do not look like bad questions.

Questions asked in no run at all (any farmer, any path, either set): q_leaf_underside.

### Clean set, with photo, honest farmer

| question | times asked | avg information gain (bits) | top-1 before -> after it | change (points) | flag | suggested action for B |
|---|---|---|---|---|---|---|
| q_lesion_shape | 433 | 0.499 | 44.6% -> 74.4% | +29.8 |  |  |
| q_spots_or_yellowing | 238 | 0.357 | 63.4% -> 83.6% | +20.2 |  |  |
| q_head_look | 177 | 0.427 | 32.8% -> 66.1% | +33.3 |  |  |
| q_white_marks | 155 | 0.395 | 73.5% -> 89.0% | +15.5 |  |  |
| q_leaf_colour | 133 | 0.274 | 65.4% -> 78.2% | +12.8 |  |  |
| q_insects_seen | 130 | 0.475 | 40.8% -> 47.7% | +6.9 |  |  |
| q_grain_look | 119 | 0.445 | 68.9% -> 84.0% | +15.1 |  |  |
| q_spot_centre | 69 | 0.385 | 63.8% -> 85.5% | +21.7 |  |  |
| q_husk_colour | 68 | 0.554 | 94.1% -> 85.3% | -8.8 | ACCURACY DROPS | Belief moves the wrong way; most common: bacterial_panicle_blight -> dead_heart (3x), normal -> bacterial_panicle_blight (2x). Review this question's likelihood rows for those diseases (an option level that favours the wrong one). |
| q_yellow_start | 57 | 0.301 | 21.1% -> 42.1% | +21.1 |  |  |
| q_shoot_number | 56 | 0.343 | 80.4% -> 83.9% | +3.6 |  |  |
| q_lesion_location | 30 | 0.210 | 83.3% -> 90.0% | +6.7 |  |  |
| q_plant_height | 28 | 0.226 | 82.1% -> 82.1% | +0.0 |  |  |
| q_shoot_pull | 20 | 0.536 | 100.0% -> 100.0% | +0.0 |  |  |
| q_grain_head | 2 | 0.289 | 0.0% -> 0.0% | +0.0 |  |  |
| q_leaf_underside | 0 | - | - | - | never asked | No run chose it. Largest likelihood gap between diseases for one option is 0.30; stages: reproductive,ripening,seedling,vegetative. Make its options separate the confused diseases more, or drop it. |
### Hard photos, with photo, honest farmer

| question | times asked | avg information gain (bits) | top-1 before -> after it | change (points) | flag | suggested action for B |
|---|---|---|---|---|---|---|
| q_lesion_shape | 985 | 0.404 | 49.2% -> 58.9% | +9.6 |  |  |
| q_spots_or_yellowing | 962 | 0.338 | 57.5% -> 75.1% | +17.6 |  |  |
| q_white_marks | 836 | 0.418 | 62.4% -> 82.9% | +20.5 |  |  |
| q_insects_seen | 643 | 0.422 | 51.5% -> 69.4% | +17.9 |  |  |
| q_yellow_start | 469 | 0.306 | 68.4% -> 71.6% | +3.2 |  |  |
| q_head_look | 417 | 0.420 | 45.8% -> 60.4% | +14.6 |  |  |
| q_leaf_colour | 404 | 0.316 | 61.9% -> 71.3% | +9.4 |  |  |
| q_grain_look | 371 | 0.466 | 55.8% -> 75.7% | +19.9 |  |  |
| q_shoot_number | 217 | 0.338 | 48.8% -> 55.8% | +6.9 |  |  |
| q_lesion_location | 145 | 0.264 | 88.3% -> 83.4% | -4.8 | ACCURACY DROPS | Belief moves the wrong way; most common: normal -> bacterial_leaf_streak (9x), normal -> hispa (2x). Review this question's likelihood rows for those diseases (an option level that favours the wrong one). |
| q_husk_colour | 116 | 0.393 | 75.9% -> 71.6% | -4.3 | ACCURACY DROPS | Belief moves the wrong way; most common: normal -> bacterial_panicle_blight (6x), bacterial_leaf_blight -> bacterial_panicle_blight (1x). Review this question's likelihood rows for those diseases (an option level that favours the wrong one). |
| q_spot_centre | 81 | 0.346 | 65.4% -> 72.8% | +7.4 |  |  |
| q_plant_height | 33 | 0.227 | 60.6% -> 60.6% | +0.0 |  |  |
| q_shoot_pull | 33 | 0.555 | 84.8% -> 84.8% | +0.0 |  |  |
| q_grain_head | 7 | 0.342 | 0.0% -> 71.4% | +71.4 |  |  |
| q_leaf_underside | 0 | - | - | - | never asked | No run chose it. Largest likelihood gap between diseases for one option is 0.30; stages: reproductive,ripening,seedling,vegetative. Make its options separate the confused diseases more, or drop it. |
### Symptom-only path, honest farmer

| question | times asked | avg information gain (bits) | top-1 before -> after it | change (points) | flag | suggested action for B |
|---|---|---|---|---|---|---|
| q_lesion_shape | 26477 | 0.477 | 16.8% -> 30.6% | +13.8 |  |  |
| q_head_look | 15360 | 0.484 | 4.0% -> 32.9% | +28.9 |  |  |
| q_spots_or_yellowing | 10463 | 0.399 | 47.8% -> 61.6% | +13.8 |  |  |
| q_yellow_start | 9643 | 0.525 | 35.4% -> 53.8% | +18.4 |  |  |
| q_insects_seen | 8950 | 0.448 | 9.4% -> 45.1% | +35.7 |  |  |
| q_leaf_colour | 6875 | 0.450 | 54.1% -> 64.7% | +10.6 |  |  |
| q_husk_colour | 2931 | 0.503 | 34.3% -> 45.9% | +11.6 |  |  |
| q_shoot_pull | 2832 | 0.580 | 53.7% -> 72.4% | +18.7 |  |  |
| q_grain_look | 2283 | 0.599 | 25.3% -> 61.5% | +36.3 |  |  |
| q_white_marks | 1601 | 0.332 | 84.3% -> 82.6% | -1.7 | ACCURACY DROPS | Belief moves the wrong way; most common: hispa -> bacterial_leaf_streak (44x). Review this question's likelihood rows for those diseases (an option level that favours the wrong one). |
| q_spot_centre | 680 | 0.371 | 53.7% -> 59.4% | +5.7 |  |  |
| q_shoot_number | 623 | 0.400 | 50.4% -> 55.1% | +4.7 |  |  |
| q_lesion_location | 332 | 0.541 | 17.8% -> 52.4% | +34.6 |  |  |
| q_grain_head | 0 | - | - | - | not asked in this set |  |
| q_leaf_underside | 0 | - | - | - | never asked | No run chose it. Largest likelihood gap between diseases for one option is 0.30; stages: reproductive,ripening,seedling,vegetative. Make its options separate the confused diseases more, or drop it. |
| q_plant_height | 0 | - | - | - | not asked in this set |  |

## 4. Symptom-only path (no CNN)

The belief starts from the context prior only; labels and stages are those of the clean set.

| farmer | runs | top-1 (confirmed and right) | escalated | confirmed correct | avg questions |
|---|---|---|---|---|---|
| honest | 30280 | 18.9% | 79.8% | 93.7% | 2.94 |
| unsure | 30280 | 8.9% | 90.3% | 92.4% | 2.97 |
| mistaken | 30280 | 12.3% | 83.5% | 74.8% | 2.95 |

## 5. Limitations

1. **The simulated answers come from the same likelihood table the engine uses.** This shows whether the questions work IF the table is right. It cannot show that the table is right.
2. **No expert has reviewed the table.** Levels are B's drafts.
3. **The hard photos are synthetic**: script-made blur, darkness and overexposure of the clean test photos. They are not real phone photos taken in a field, and they come from only the 300 clean photos used to tune the gate.
4. The same clean photos were used to tune the gate, and the test photos come from the same dataset as the training photos. The CNN will probably be weaker in the field.
5. Only the images the CNN is unsure about reach a question, so pair and question rows can rest on few images (the images column shows how many). Repeats vary the answers, not the images.
6. Crop stages are drawn at random and the stage cut-offs (20, 55, 90 days) are placeholders. The context prior is flat and the season is always virippu.
7. Unsure 30% and mistaken 20% are assumptions, not measurements. Mistakes are random; real ones may lean one way.
