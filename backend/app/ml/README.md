# Disease classifier

predict() returns softmax(logits / T), applied exactly once. The engine must not apply T again.

`T` is the temperature fitted on the validation set by `training/train_disease_classifier.ipynb`,
which writes it to `disease_classifier_v1/temperature.json` (`"temperature": 0.5893…`).
`Classifier.__init__` reads it from that file (`classifier.py`, `self.temperature = read("temperature.json")["temperature"]`);
the number is not typed anywhere in the code. A new model export therefore needs no code change.

## How to call it

```python
from app.ml.classifier import get_classifier, InvalidImageError, ImageTooLargeError

classifier = get_classifier()          # loads the model once per process (main.py does this at startup)
with open("leaf.jpg", "rb") as f:
    result = classifier.predict(f.read())  # bytes of a JPEG or PNG

result.probs   # {"bacterial_leaf_blight": 0.01, ..., "blast": 0.91, ...}  all 10 classes, sum = 1
result.top3    # [{"disease_id": "blast", "prob": 0.91}, ...]  best first
result.energy  # -3.9  (OOD score)
```

## Result of `predict(image_bytes)`

| Field | Type | Meaning |
|---|---|---|
| `probs` | `dict[str, float]` | probability of every class, already temperature-scaled, in `class_names.json` order. Give this to the engine as is |
| `top3` | `list[{"disease_id", "prob"}]` | the three best classes, for the API (`TopPrediction` in `openapi.yaml`) |
| `energy` | `float` | out-of-distribution score, `-T * logsumexp(logits / T)`. Lower (more negative) means more like the training photos; the 20 test photos range from -5.4 to -2.6. Logged on every call; no threshold yet |
| `logits` | `numpy` array | raw model output before temperature; internal, do not use for probabilities |

## Errors

| Photo | Error | API status (to be mapped in A6) |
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
Last run (2026-12-15): PASS, same top-1 on 20 of 20 photos, largest probability difference 2.4e-07 (limit 0.01).

## Speed

`predict()` takes **0.30 seconds** on average (slowest 0.32 s; 20 runs after one warm-up, 480 x 640 photos, laptop CPU, 2026-12-15). Earlier runs on 2026-12-14 gave 0.3 to 0.4 s. Target: under 2 seconds.
