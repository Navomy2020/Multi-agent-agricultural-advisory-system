# Disease classifier

`predict()` returns `softmax(logits / 0.589)`: calibrated probabilities for all 10 classes, summing to 1, so the engine (C) must not apply the temperature again.

The exact temperature (0.58933) is read from `disease_classifier_v1/temperature.json`.

## Result of `predict(image_bytes)`

| Field | Meaning |
|---|---|
| `probs` | probability of every class, for the engine |
| `top3` | the three best classes, for the API |
| `energy` | out-of-distribution score, `-T * logsumexp(logits / T)`. Lower (more negative) means more like the training photos. Logged on every call; no threshold yet |
| `logits` | raw model output, internal |

## Errors

| Photo | Error | API status (to be mapped later) |
|---|---|---|
| Not an image | `InvalidImageError` | 422 |
| Damaged or cut-off image | `CorruptImageError` | 422 |
| A side shorter than 384 pixels | `ImageTooSmallError` | 422 |
| Over 5 MB, or over about 89 million pixels | `ImageTooLargeError` | 413 |

`CorruptImageError` and `ImageTooSmallError` are kinds of `InvalidImageError`, so the API only has to catch two errors.

## Preprocessing

Copied from `training/eval_onnx.py`; do not change it. Two things to know:

- **No flip averaging (TTA) in our code.** `model.onnx` already averages the photo and its mirror image internally. Adding it again would only double the time.
- **One extra step:** we first turn the photo upright using its EXIF tag, because phones often store photos sideways. The test photos have no such tag, so this does not affect the comparison.

`python scripts/compare_onnx.py` checks that we still match `eval_onnx.py` and measures the speed.

## Speed

`predict()` takes **0.3 to 0.4 seconds** on average (two measurements of 20 runs each, 480 x 640 photos, laptop CPU, 2026-12-14). Target: under 2 seconds.
