# Review slide: numbers and limits (member C, engine)

Sources: `engine/reports/simulation_v1.md` (full sets, default settings 0.85 / 0.02 / 0.40, 20 repeats) and
`engine/reports/threshold_sweep.md` (hold-out half only, 5 repeats). Knowledge data: B's Part 1 (15 questions, 64 options, 640 likelihoods).
"Clean" = 1514 test photos of `training/preds_test.csv`. "Hard" = 1929 synthetic degraded copies that pass the input gate.

## Five numbers

1. **The photo model is right on 97.4% of clean photos and 95.7% of hard photos.**
   Source: simulation_v1 section 1, "CNN alone top-1", clean set and hard set, all runs. It is the same for every farmer.
2. **The questions add little: +0.5 points (clean) and +0.7 points (hard) with an honest farmer; 0.0 and -0.1 with a mistaken farmer.**
   Source: simulation_v1 section 1, "change (points)", default settings. Cause: the engine asks only 0.06 (clean) and 0.14 (hard)
   questions per case, because the photo is usually confident already.
3. **Without a photo, 25.8% of cases end in a correct confirmation and 72.8% are sent to an expert.**
   Source: simulation_v1 section 4, symptom-only path, honest farmer, clean-set labels. Mistaken farmer: 16.3% and 79.4%.
4. **Raising the confirm threshold from 0.85 to 0.95 raises the accuracy of confirmed cases from 97.8% to 98.9% (clean) and from 98.2% to 98.8% (hard); escalations go from 0.6% to 2.6% (clean) and from 2.0% to 5.1% (hard).**
   Source: threshold_sweep, hold-out half, mistaken farmer, min info gain 0.02, OOD cut-off 0.40. Chart: `threshold_tradeoff.png`.
5. **Confident wrong answers: with the default setting, 1.9% (clean) and 1.0% (hard) of cases are confirmed wrong with 0 questions; at 0.95 this is 0.9% (clean) and 0.8% (hard).**
   Source: threshold_sweep, hold-out half, mistaken farmer ("confirmed wrong, 0 questions" as a share of all runs; the honest farmer gives the same counts, because no question is asked).

The recommended setting is confirm_threshold 0.95 (min_info_gain_bits 0.02 and ood_max_prob 0.40 stay as they are).

## Limitations (say these on the slide)

- **The simulated farmer answers from the same likelihood table the engine uses.** The results show the questions work if the table is right; they cannot show that the table is right. No expert has reviewed it.
- **The hard photos are synthetic** (script-made blur, darkness, overexposure of 300 clean test photos). **There are no real farmer photos yet**, so the field accuracy is unknown and probably lower.
- **Confident wrong answers skip the questions.** When the photo model is sure and wrong (1% to 2% of cases), the engine confirms at once and never asks, so the questions cannot catch it. A higher threshold reduces this but does not remove it.
- The threshold sweep covers 0.70 to 0.95. The best value was at the edge of the range, so a higher threshold was not tested. `min_info_gain_bits` (0.01 to 0.05) and `ood_max_prob` (0.30 to 0.50) change the photo results by less than 0.7 points, so they are not tuned.
- Farmer behaviour (30% "not sure", 20% mistaken) and crop stages are assumptions, not measurements.
