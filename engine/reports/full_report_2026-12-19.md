181680 runs, seed 42, 20 repeats

### With photo: overall

| farmer | cases | images | runs | CNN alone | start belief | after questions | gain (points) | confirmed: correct | escalated | avg questions |
|---|---|---|---|---|---|---|---|---|---|---|
| honest | all | 1514 | 30280 | 97.4% | 97.2% | 98.2% | +0.9 | 98.5% | 0.7% | 0.057 |
| honest | questioned only | 51 | 1020 | 62.7% | 56.9% | 89.1% | +26.4 | 95.2% | 19.5% | 1.681 |
| unsure | all | 1514 | 30280 | 97.4% | 97.2% | 98.1% | +0.7 | 98.5% | 1.2% | 0.068 |
| unsure | questioned only | 51 | 1020 | 62.7% | 56.9% | 83.6% | +20.9 | 94.2% | 34.4% | 2.018 |
| mistaken | all | 1514 | 30280 | 97.4% | 97.2% | 97.8% | +0.4 | 98.3% | 0.9% | 0.061 |
| mistaken | questioned only | 51 | 1020 | 62.7% | 56.9% | 76.0% | +13.2 | 86.0% | 26.4% | 1.817 |

### Hard pairs: target +10 points

| farmer | pair | images | CNN alone | after questions | gain | largest possible gain | +10 target | questioned images | questioned: CNN | questioned: start | questioned: after | questioned: gain |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| honest | tungro / blast | 403 | 98.3% | 99.2% | +0.9 | 1.7 | **NOT MET** | 17 | 58.8% | 41.2% | 80.3% | +21.5 |
| honest | downy_mildew / brown_spot | 223 | 97.3% | 98.5% | +1.1 | 2.7 | **NOT MET** | 8 | 62.5% | 50.0% | 94.4% | +31.9 |
| honest | bacterial_panicle_blight / normal | 305 | 99.0% | 99.2% | +0.2 | 1.0 | **NOT MET** | 12 | 91.7% | 91.7% | 97.1% | +5.4 |
| honest | downy_mildew / blast | 327 | 99.1% | 99.3% | +0.2 | 0.9 | **NOT MET** | 9 | 88.9% | 66.7% | 96.1% | +7.2 |
| honest | normal / tungro | 408 | 99.3% | 99.5% | +0.3 | 0.7 | **NOT MET** | 17 | 88.2% | 76.5% | 94.7% | +6.5 |
| unsure | tungro / blast | 403 | 98.3% | 98.9% | +0.6 | 1.7 | **NOT MET** | 17 | 58.8% | 41.2% | 73.8% | +15.0 |
| unsure | downy_mildew / brown_spot | 223 | 97.3% | 98.2% | +0.9 | 2.7 | **NOT MET** | 8 | 62.5% | 50.0% | 88.1% | +25.6 |
| unsure | bacterial_panicle_blight / normal | 305 | 99.0% | 99.2% | +0.2 | 1.0 | **NOT MET** | 12 | 91.7% | 91.7% | 96.2% | +4.6 |
| unsure | downy_mildew / blast | 327 | 99.1% | 99.1% | +0.0 | 0.9 | **NOT MET** | 9 | 88.9% | 66.7% | 90.6% | +1.7 |
| unsure | normal / tungro | 408 | 99.3% | 99.4% | +0.2 | 0.7 | **NOT MET** | 17 | 88.2% | 76.5% | 92.4% | +4.1 |
| mistaken | tungro / blast | 403 | 98.3% | 98.7% | +0.5 | 1.7 | **NOT MET** | 17 | 58.8% | 41.2% | 69.7% | +10.9 |
| mistaken | downy_mildew / brown_spot | 223 | 97.3% | 97.9% | +0.6 | 2.7 | **NOT MET** | 8 | 62.5% | 50.0% | 79.4% | +16.9 |
| mistaken | bacterial_panicle_blight / normal | 305 | 99.0% | 98.9% | -0.2 | 1.0 | **NOT MET** | 12 | 91.7% | 91.7% | 87.5% | -4.2 |
| mistaken | downy_mildew / blast | 327 | 99.1% | 99.0% | -0.1 | 0.9 | **NOT MET** | 9 | 88.9% | 66.7% | 86.1% | -2.8 |
| mistaken | normal / tungro | 408 | 99.3% | 99.2% | -0.0 | 0.7 | **NOT MET** | 17 | 88.2% | 76.5% | 87.4% | -0.9 |

### With photo: per class

honest:

| true class | images | CNN alone | after questions | gain | confirmed: correct | escalated | avg questions | questioned images |
|---|---|---|---|---|---|---|---|---|
| bacterial_leaf_blight | 70 | 98.6% | 98.6% | +0.0 | 98.6% | 0.1% | 0.017 | 1 |
| bacterial_leaf_streak | 53 | 98.1% | 98.1% | +0.0 | 98.1% | 0.0% | 0.000 | 0 |
| bacterial_panicle_blight | 50 | 96.0% | 99.9% | +3.9 | 99.9% | 0.1% | 0.048 | 2 |
| blast | 251 | 97.6% | 98.4% | +0.8 | 98.6% | 0.9% | 0.069 | 9 |
| brown_spot | 140 | 98.6% | 98.5% | -0.0 | 98.6% | 0.1% | 0.024 | 3 |
| dead_heart | 212 | 100.0% | 100.0% | +0.0 | 100.0% | 0.0% | 0.005 | 1 |
| downy_mildew | 88 | 89.8% | 93.7% | +3.9 | 93.9% | 0.6% | 0.105 | 6 |
| hispa | 229 | 98.7% | 98.6% | -0.0 | 98.6% | 0.1% | 0.022 | 4 |
| normal | 262 | 96.9% | 97.8% | +0.9 | 97.9% | 0.4% | 0.072 | 14 |
| tungro | 159 | 95.0% | 97.4% | +2.4 | 98.9% | 3.5% | 0.170 | 11 |

unsure:

| true class | images | CNN alone | after questions | gain | confirmed: correct | escalated | avg questions | questioned images |
|---|---|---|---|---|---|---|---|---|
| bacterial_leaf_blight | 70 | 98.6% | 98.6% | +0.0 | 98.6% | 0.1% | 0.024 | 1 |
| bacterial_leaf_streak | 53 | 98.1% | 98.1% | +0.0 | 98.1% | 0.0% | 0.000 | 0 |
| bacterial_panicle_blight | 50 | 96.0% | 99.8% | +3.8 | 100.0% | 0.5% | 0.063 | 2 |
| blast | 251 | 97.6% | 98.0% | +0.4 | 98.6% | 1.3% | 0.078 | 9 |
| brown_spot | 140 | 98.6% | 98.5% | -0.1 | 98.6% | 0.6% | 0.035 | 3 |
| dead_heart | 212 | 100.0% | 100.0% | -0.0 | 100.0% | 0.1% | 0.008 | 1 |
| downy_mildew | 88 | 89.8% | 93.1% | +3.3 | 93.9% | 2.0% | 0.139 | 6 |
| hispa | 229 | 98.7% | 98.6% | -0.1 | 98.7% | 0.3% | 0.028 | 4 |
| normal | 262 | 96.9% | 97.8% | +0.8 | 97.9% | 1.3% | 0.095 | 14 |
| tungro | 159 | 95.0% | 96.9% | +1.9 | 98.9% | 4.3% | 0.179 | 11 |

mistaken:

| true class | images | CNN alone | after questions | gain | confirmed: correct | escalated | avg questions | questioned images |
|---|---|---|---|---|---|---|---|---|
| bacterial_leaf_blight | 70 | 98.6% | 98.4% | -0.2 | 98.4% | 0.1% | 0.022 | 1 |
| bacterial_leaf_streak | 53 | 98.1% | 98.1% | +0.0 | 98.1% | 0.0% | 0.000 | 0 |
| bacterial_panicle_blight | 50 | 96.0% | 99.5% | +3.5 | 99.9% | 0.7% | 0.056 | 2 |
| blast | 251 | 97.6% | 97.9% | +0.3 | 98.6% | 1.1% | 0.074 | 9 |
| brown_spot | 140 | 98.6% | 98.2% | -0.3 | 98.4% | 0.3% | 0.029 | 3 |
| dead_heart | 212 | 100.0% | 100.0% | -0.0 | 100.0% | 0.0% | 0.006 | 1 |
| downy_mildew | 88 | 89.8% | 92.3% | +2.5 | 93.0% | 1.4% | 0.111 | 6 |
| hispa | 229 | 98.7% | 98.4% | -0.3 | 98.6% | 0.2% | 0.026 | 4 |
| normal | 262 | 96.9% | 97.3% | +0.3 | 97.5% | 0.9% | 0.083 | 14 |
| tungro | 159 | 95.0% | 96.5% | +1.5 | 98.2% | 3.5% | 0.169 | 11 |

### With photo: per question

honest:

| question | times asked | images | avg gain (bits) | top-1 before -> after it | change | final top-1 when asked | when other questions were asked | flag |
|---|---|---|---|---|---|---|---|---|
| q_lesion_shape | 433 | 31 | 0.499 | 44.6% -> 74.4% | +29.8 | 82.2% | 94.2% |  |
| q_spots_or_yellowing | 238 | 25 | 0.357 | 63.4% -> 83.6% | +20.2 | 90.3% | 88.7% |  |
| q_head_look | 177 | 17 | 0.427 | 32.8% -> 66.1% | +33.3 | 72.9% | 92.5% |  |
| q_white_marks | 155 | 19 | 0.395 | 73.5% -> 89.0% | +15.5 | 94.2% | 88.2% |  |
| q_leaf_colour | 133 | 20 | 0.274 | 65.4% -> 78.2% | +12.8 | 82.0% | 90.2% |  |
| q_insects_seen | 130 | 19 | 0.475 | 40.8% -> 47.7% | +6.9 | 69.2% | 92.0% |  |
| q_grain_look | 119 | 12 | 0.445 | 68.9% -> 84.0% | +15.1 | 87.4% | 89.3% |  |
| q_spot_centre | 69 | 8 | 0.385 | 63.8% -> 85.5% | +21.7 | 88.4% | 89.2% |  |
| q_husk_colour | 68 | 6 | 0.554 | 94.1% -> 85.3% | -8.8 | 91.2% | 89.0% | ACCURACY DROPS |
| q_yellow_start | 57 | 8 | 0.301 | 21.1% -> 42.1% | +21.1 | 66.7% | 90.4% |  |
| q_shoot_number | 56 | 11 | 0.343 | 80.4% -> 83.9% | +3.6 | 87.5% | 89.2% |  |
| q_lesion_location | 30 | 6 | 0.210 | 83.3% -> 90.0% | +6.7 | 90.0% | 89.1% |  |
| q_plant_height | 28 | 5 | 0.226 | 82.1% -> 82.1% | +0.0 | 85.7% | 89.2% |  |
| q_shoot_pull | 20 | 1 | 0.536 | 100.0% -> 100.0% | +0.0 | 100.0% | 88.9% |  |
| q_grain_head | 2 | 1 | 0.289 | 0.0% -> 0.0% | +0.0 | 50.0% | 89.2% |  |
| q_leaf_underside | 0 | 0 | - | - -> - | - | - | 89.1% | never asked |

unsure:

| question | times asked | images | avg gain (bits) | top-1 before -> after it | change | final top-1 when asked | when other questions were asked | flag |
|---|---|---|---|---|---|---|---|---|
| q_lesion_shape | 454 | 31 | 0.494 | 41.9% -> 62.3% | +20.5 | 76.0% | 89.8% |  |
| q_spots_or_yellowing | 260 | 31 | 0.355 | 61.2% -> 76.5% | +15.4 | 84.6% | 83.3% |  |
| q_head_look | 227 | 19 | 0.403 | 35.7% -> 58.1% | +22.5 | 65.6% | 88.8% |  |
| q_leaf_colour | 216 | 34 | 0.276 | 64.8% -> 75.0% | +10.2 | 76.9% | 85.4% |  |
| q_white_marks | 168 | 17 | 0.382 | 75.0% -> 82.7% | +7.7 | 89.3% | 82.5% |  |
| q_insects_seen | 150 | 20 | 0.436 | 55.3% -> 58.7% | +3.3 | 74.0% | 85.3% |  |
| q_grain_look | 106 | 13 | 0.443 | 58.5% -> 74.5% | +16.0 | 81.1% | 83.9% |  |
| q_shoot_number | 85 | 18 | 0.318 | 72.9% -> 82.4% | +9.4 | 83.5% | 83.6% |  |
| q_yellow_start | 80 | 10 | 0.323 | 43.8% -> 47.5% | +3.7 | 57.5% | 85.9% |  |
| q_spot_centre | 79 | 11 | 0.385 | 53.2% -> 68.4% | +15.2 | 81.0% | 83.8% |  |
| q_plant_height | 69 | 9 | 0.255 | 68.1% -> 78.3% | +10.1 | 88.4% | 83.3% |  |
| q_lesion_location | 66 | 14 | 0.233 | 75.8% -> 84.8% | +9.1 | 84.8% | 83.5% |  |
| q_husk_colour | 61 | 4 | 0.574 | 98.4% -> 95.1% | -3.3 | 93.4% | 83.0% | ACCURACY DROPS |
| q_shoot_pull | 21 | 2 | 0.525 | 100.0% -> 95.2% | -4.8 | 90.5% | 83.5% | ACCURACY DROPS |
| q_grain_head | 16 | 2 | 0.329 | 93.8% -> 87.5% | -6.2 | 87.5% | 83.6% | ACCURACY DROPS |
| q_leaf_underside | 0 | 0 | - | - -> - | - | - | 83.6% | never asked |

mistaken:

| question | times asked | images | avg gain (bits) | top-1 before -> after it | change | final top-1 when asked | when other questions were asked | flag |
|---|---|---|---|---|---|---|---|---|
| q_lesion_shape | 447 | 36 | 0.494 | 42.1% -> 63.5% | +21.5 | 67.1% | 82.9% |  |
| q_spots_or_yellowing | 257 | 30 | 0.359 | 61.5% -> 70.8% | +9.3 | 75.9% | 76.0% |  |
| q_head_look | 192 | 19 | 0.418 | 28.6% -> 49.5% | +20.8 | 51.0% | 81.8% |  |
| q_white_marks | 167 | 18 | 0.385 | 73.1% -> 73.7% | +0.6 | 83.8% | 74.4% |  |
| q_leaf_colour | 158 | 30 | 0.267 | 53.8% -> 62.7% | +8.9 | 64.6% | 78.1% |  |
| q_insects_seen | 135 | 21 | 0.462 | 42.2% -> 48.9% | +6.7 | 60.0% | 78.4% |  |
| q_grain_look | 110 | 11 | 0.458 | 61.8% -> 63.6% | +1.8 | 66.4% | 77.1% |  |
| q_husk_colour | 75 | 7 | 0.553 | 82.7% -> 66.7% | -16.0 | 73.3% | 76.2% | ACCURACY DROPS |
| q_spot_centre | 72 | 9 | 0.379 | 63.9% -> 80.6% | +16.7 | 81.9% | 75.5% |  |
| q_yellow_start | 67 | 13 | 0.298 | 23.9% -> 35.8% | +11.9 | 46.3% | 78.1% |  |
| q_shoot_number | 63 | 10 | 0.336 | 60.3% -> 65.1% | +4.8 | 73.0% | 76.2% |  |
| q_lesion_location | 55 | 11 | 0.271 | 56.4% -> 67.3% | +10.9 | 69.1% | 76.4% |  |
| q_plant_height | 30 | 5 | 0.220 | 63.3% -> 40.0% | -23.3 | 70.0% | 76.2% | ACCURACY DROPS |
| q_shoot_pull | 21 | 2 | 0.542 | 95.2% -> 81.0% | -14.3 | 85.7% | 75.8% | ACCURACY DROPS |
| q_grain_head | 4 | 1 | 0.289 | 0.0% -> 50.0% | +50.0 | 75.0% | 76.0% |  |
| q_leaf_underside | 0 | 0 | - | - -> - | - | - | 76.0% | never asked |

Never asked by any farmer: q_leaf_underside

### Symptom-only: overall

| farmer | stage | runs | top-1 at the end | escalated | confirmed: correct | avg questions |
|---|---|---|---|---|---|---|
| honest | all | 30280 | 61.1% | 79.8% | 93.7% | 2.94 |
| honest | seedling | 7520 | 64.0% | 80.4% | 95.7% | 3.00 |
| honest | vegetative | 7400 | 63.8% | 79.4% | 95.8% | 3.00 |
| honest | reproductive | 7580 | 58.2% | 79.1% | 91.7% | 2.89 |
| honest | ripening | 7780 | 58.5% | 80.3% | 91.9% | 2.88 |
| unsure | all | 30280 | 46.9% | 90.3% | 92.4% | 2.97 |
| unsure | seedling | 7520 | 50.0% | 91.3% | 97.4% | 3.00 |
| unsure | vegetative | 7400 | 49.9% | 90.6% | 94.8% | 3.00 |
| unsure | reproductive | 7580 | 43.7% | 89.2% | 90.3% | 2.94 |
| unsure | ripening | 7780 | 44.2% | 90.3% | 88.2% | 2.94 |
| mistaken | all | 30280 | 42.4% | 83.5% | 74.8% | 2.95 |
| mistaken | seedling | 7520 | 44.5% | 84.8% | 79.0% | 3.00 |
| mistaken | vegetative | 7400 | 43.0% | 84.3% | 79.2% | 3.00 |
| mistaken | reproductive | 7580 | 40.7% | 82.3% | 71.3% | 2.90 |
| mistaken | ripening | 7780 | 41.4% | 82.8% | 70.9% | 2.89 |

### Symptom-only: per class

| true class | honest: top-1 | honest: escalated | unsure: top-1 | unsure: escalated | mistaken: top-1 | mistaken: escalated |
|---|---|---|---|---|---|---|
| bacterial_leaf_blight | 32.1% | 98.7% | 26.9% | 99.2% | 25.4% | 94.6% |
| bacterial_leaf_streak | 66.7% | 97.9% | 53.8% | 99.3% | 43.4% | 94.6% |
| bacterial_panicle_blight | 42.0% | 98.3% | 17.3% | 98.7% | 31.6% | 95.7% |
| blast | 68.1% | 66.3% | 55.3% | 88.0% | 49.5% | 75.7% |
| brown_spot | 73.9% | 99.1% | 52.6% | 99.5% | 48.6% | 95.4% |
| dead_heart | 71.1% | 48.7% | 60.7% | 68.5% | 52.0% | 62.9% |
| downy_mildew | 45.5% | 68.6% | 32.6% | 82.7% | 34.3% | 75.3% |
| hispa | 57.8% | 84.9% | 29.0% | 94.0% | 34.9% | 88.1% |
| normal | 59.7% | 99.3% | 53.7% | 99.6% | 39.8% | 96.5% |
| tungro | 58.0% | 72.2% | 48.5% | 89.2% | 43.0% | 77.2% |

### Symptom-only: which question comes 1st, 2nd, 3rd (honest)

| stage | position | share of the runs at that stage |
|---|---|---|
| seedling | 1 | q_lesion_shape 100% |
| seedling | 2 | q_insects_seen 34%, q_spots_or_yellowing 25%, q_leaf_colour 25%, q_yellow_start 16% |
| seedling | 3 | q_spots_or_yellowing 31%, q_yellow_start 23%, q_shoot_pull 19%, q_leaf_colour 11%, q_white_marks 10% |
| vegetative | 1 | q_lesion_shape 100% |
| vegetative | 2 | q_insects_seen 34%, q_leaf_colour 25%, q_spots_or_yellowing 24%, q_yellow_start 18% |
| vegetative | 3 | q_spots_or_yellowing 31%, q_yellow_start 23%, q_shoot_pull 19%, q_white_marks 11%, q_leaf_colour 10% |
| reproductive | 1 | q_head_look 100% |
| reproductive | 2 | q_lesion_shape 69%, q_yellow_start 17%, q_grain_look 14% |
| reproductive | 3 | q_insects_seen 27%, q_husk_colour 18%, q_spots_or_yellowing 13%, q_leaf_colour 12%, q_yellow_start 8% |
| ripening | 1 | q_head_look 100% |
| ripening | 2 | q_lesion_shape 70%, q_grain_look 15%, q_yellow_start 15% |
| ripening | 3 | q_insects_seen 24%, q_husk_colour 20%, q_spots_or_yellowing 16%, q_leaf_colour 10%, q_yellow_start 8% |

Broad questions, position counts (honest): q_lesion_location: 0, 0, 332; q_insects_seen: 0, 5082, 3868; q_spots_or_yellowing: 0, 3626, 6837

### Symptom-only: per question

honest:

| question | times asked | images | avg gain (bits) | top-1 before -> after it | change | final top-1 when asked | when other questions were asked | flag |
|---|---|---|---|---|---|---|---|---|
| q_lesion_shape | 26477 | 1513 | 0.477 | 16.8% -> 30.6% | +13.8 | 59.5% | 72.1% |  |
| q_head_look | 15360 | 768 | 0.484 | 4.0% -> 32.9% | +28.9 | 58.4% | 63.9% |  |
| q_spots_or_yellowing | 10463 | 1308 | 0.399 | 47.8% -> 61.6% | +13.8 | 68.3% | 57.3% |  |
| q_yellow_start | 9643 | 1419 | 0.525 | 35.4% -> 53.8% | +18.4 | 55.3% | 63.8% |  |
| q_insects_seen | 8950 | 1278 | 0.448 | 9.4% -> 45.1% | +35.7 | 51.2% | 65.2% |  |
| q_leaf_colour | 6875 | 1140 | 0.450 | 54.1% -> 64.7% | +10.6 | 72.9% | 57.6% |  |
| q_husk_colour | 2931 | 707 | 0.503 | 34.3% -> 45.9% | +11.6 | 45.9% | 62.7% |  |
| q_shoot_pull | 2832 | 605 | 0.580 | 53.7% -> 72.4% | +18.7 | 72.4% | 59.9% |  |
| q_grain_look | 2283 | 558 | 0.599 | 25.3% -> 61.5% | +36.3 | 63.9% | 60.9% |  |
| q_white_marks | 1601 | 289 | 0.332 | 84.3% -> 82.6% | -1.7 | 82.6% | 59.9% | ACCURACY DROPS |
| q_spot_centre | 680 | 290 | 0.371 | 53.7% -> 59.4% | +5.7 | 59.4% | 61.1% |  |
| q_shoot_number | 623 | 350 | 0.400 | 50.4% -> 55.1% | +4.7 | 55.1% | 61.2% |  |
| q_lesion_location | 332 | 245 | 0.541 | 17.8% -> 52.4% | +34.6 | 52.4% | 61.2% |  |
| q_leaf_underside | 0 | 0 | - | - -> - | - | - | 61.1% | never asked |
| q_grain_head | 0 | 0 | - | - -> - | - | - | 61.1% | never asked |
| q_plant_height | 0 | 0 | - | - -> - | - | - | 61.1% | never asked |

unsure:

| question | times asked | images | avg gain (bits) | top-1 before -> after it | change | final top-1 when asked | when other questions were asked | flag |
|---|---|---|---|---|---|---|---|---|
| q_lesion_shape | 27426 | 1514 | 0.473 | 12.5% -> 24.0% | +11.5 | 45.2% | 62.9% |  |
| q_head_look | 15360 | 768 | 0.484 | 4.0% -> 24.0% | +20.0 | 43.9% | 49.9% |  |
| q_yellow_start | 13458 | 1504 | 0.488 | 19.5% -> 36.8% | +17.2 | 42.4% | 50.5% |  |
| q_leaf_colour | 8528 | 1321 | 0.450 | 38.6% -> 49.9% | +11.3 | 53.0% | 44.5% |  |
| q_spots_or_yellowing | 7816 | 1164 | 0.409 | 43.8% -> 54.2% | +10.5 | 58.0% | 43.1% |  |
| q_insects_seen | 6523 | 1263 | 0.448 | 9.3% -> 34.2% | +24.9 | 39.1% | 49.0% |  |
| q_lesion_location | 3274 | 1139 | 0.421 | 29.4% -> 31.4% | +2.0 | 31.4% | 48.8% |  |
| q_grain_look | 2318 | 640 | 0.556 | 27.8% -> 46.0% | +18.2 | 49.6% | 46.7% |  |
| q_shoot_pull | 2029 | 547 | 0.598 | 60.6% -> 69.0% | +8.3 | 69.0% | 45.3% |  |
| q_husk_colour | 1396 | 568 | 0.503 | 35.9% -> 42.5% | +6.6 | 42.5% | 47.1% |  |
| q_shoot_number | 751 | 366 | 0.444 | 35.8% -> 46.7% | +10.9 | 46.7% | 46.9% |  |
| q_white_marks | 741 | 201 | 0.332 | 86.5% -> 85.8% | -0.7 | 85.8% | 45.9% | ACCURACY DROPS |
| q_spot_centre | 310 | 183 | 0.371 | 55.5% -> 59.7% | +4.2 | 59.7% | 46.8% |  |
| q_leaf_underside | 0 | 0 | - | - -> - | - | - | 46.9% | never asked |
| q_grain_head | 0 | 0 | - | - -> - | - | - | 46.9% | never asked |
| q_plant_height | 0 | 0 | - | - -> - | - | - | 46.9% | never asked |

mistaken:

| question | times asked | images | avg gain (bits) | top-1 before -> after it | change | final top-1 when asked | when other questions were asked | flag |
|---|---|---|---|---|---|---|---|---|
| q_lesion_shape | 25965 | 1514 | 0.479 | 14.8% -> 24.6% | +9.7 | 41.3% | 48.8% |  |
| q_head_look | 15360 | 768 | 0.484 | 4.0% -> 27.8% | +23.8 | 41.1% | 43.8% |  |
| q_yellow_start | 10567 | 1502 | 0.536 | 26.5% -> 37.2% | +10.7 | 37.9% | 44.8% |  |
| q_spots_or_yellowing | 10027 | 1350 | 0.398 | 37.3% -> 44.8% | +7.4 | 48.0% | 39.6% |  |
| q_insects_seen | 7973 | 1407 | 0.447 | 7.9% -> 34.1% | +26.2 | 36.6% | 44.5% |  |
| q_leaf_colour | 6967 | 1341 | 0.457 | 41.7% -> 47.6% | +5.9 | 51.4% | 39.7% |  |
| q_shoot_pull | 3016 | 697 | 0.584 | 40.8% -> 46.0% | +5.1 | 46.0% | 42.0% |  |
| q_husk_colour | 2858 | 732 | 0.503 | 28.1% -> 30.8% | +2.6 | 30.8% | 43.6% |  |
| q_grain_look | 2632 | 687 | 0.599 | 17.5% -> 38.1% | +20.6 | 39.6% | 42.7% |  |
| q_white_marks | 1324 | 371 | 0.332 | 71.5% -> 62.2% | -9.3 | 62.2% | 41.5% | ACCURACY DROPS |
| q_shoot_number | 997 | 605 | 0.399 | 30.6% -> 33.2% | +2.6 | 33.2% | 42.7% |  |
| q_spot_centre | 849 | 433 | 0.371 | 36.0% -> 39.2% | +3.2 | 39.2% | 42.5% |  |
| q_lesion_location | 696 | 420 | 0.540 | 12.9% -> 40.2% | +27.3 | 40.2% | 42.4% |  |
| q_leaf_underside | 0 | 0 | - | - -> - | - | - | 42.4% | never asked |
| q_grain_head | 0 | 0 | - | - -> - | - | - | 42.4% | never asked |
| q_plant_height | 0 | 0 | - | - -> - | - | - | 42.4% | never asked |

Never asked by any farmer: q_grain_head, q_leaf_underside, q_plant_height

