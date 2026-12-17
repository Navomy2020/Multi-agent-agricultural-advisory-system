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

## Input gate

`gate.check(image)` runs before the model and refuses photos that are too blurry, too dark
or overexposed. It returns a `GateResult`: `reason` is `None` (PASS) or the message key that
tells the farmer to take the photo again. `Classifier.classify(image_bytes)` is the flow:
decode, gate, then `predict` only if the gate passed (`prediction` is `None` otherwise).
`predict()` alone still runs the model without the gate. The API maps a refusal to `RETAKE`
in A6.

| Reason (message key in `docs/contracts/message_keys.yaml`) | Refused when |
|---|---|
| `gate.dark` | mean brightness < `mean_min`, or share of near-black pixels > `dark_share_max` |
| `gate.overexposed` | mean brightness > `mean_max`, or share of near-white pixels > `bright_share_max` |
| `gate.blurry` | variance of the Laplacian < `blur_min` |

Light is checked before blur, because a dark or washed-out photo has few edges too.
The catalogue has no `gate.bright`; `gate.overexposed` is its key for a too-bright photo.

**Rice-or-not** (DECISIONS.md #4, kept): nothing is refused yet. `predict()` logs the
energy score of every photo, so that a threshold can be measured later. Key: `gate.not_rice`
in the catalogue (DECISIONS.md calls it `retake.not_rice`; the catalogue's name is the one to use).

### How it measures

Every photo is measured on the 384 x 384 centre square the CNN sees (shorter side resized
to 384 with `INTER_AREA`, then centre crop), in grey. Because the size is fixed, the size of
the original photo hardly changes the values: a test photo enlarged to 12 MP measures 5-15%
higher, while the raw Laplacian variance of the 12 MP copy would be hundreds of times lower
(1312 -> 3.6). Near-black = grey value <= 20, near-white = grey value >= 250. These two levels
are definitions, not tuned.

All numbers are in `gate_config.yaml`; none are in the code.

### Thresholds and how they were chosen

| Setting | Value |
|---|---|
| `blur_min` | 219 |
| `mean_min` | 55.7 |
| `dark_share_max` | 0.2428 |
| `mean_max` | 219.5 |
| `bright_share_max` | 0.07319 |

We have no real bad photos of paddy leaves yet, so **the bad photos are synthetic**:
`scripts/make_degraded.py` takes 300 random test photos (seed 0) and makes motion blur,
Gaussian blur, dark (gamma + noise) and overexposed (brighter with clipping, lower contrast)
copies at 4 severities each, 4800 copies in `data/gate_synthetic/` (git-ignored).
**These photos are only used to tune the gate. CNN accuracy on them is not a result of the
model and must not be reported as one**; the model's accuracy is in `disease_classifier_v1/metrics.json`.

`scripts/tune_gate.py` runs the gate and `predict()` on the originals and every copy. For
each rule, the photos of one degradation type are sorted by the measured value from good to
bad; the threshold is where CNN top-1 accuracy (in a window of 100 photos) first falls more
than 10 points below the originals (98.0%). Blur takes the stricter of motion blur (219) and
Gaussian blur (5.0). The rules together had to refuse under 2% of the good test photos.

Measured 2026-12-17:

| Photos | Refused |
|---|---|
| Good: all 1514 test photos | **22 (1.5%)**, all `gate.blurry` |
| Motion blur, severity 1 / 2 / 3 / 4 | 24% / 47% / 71% / 91% |
| Gaussian blur, severity 1 / 2 / 3 / 4 | 36% / 100% / 100% / 100% |
| Dark, severity 1 / 2 / 3 / 4 | 1% / 16% / 55% / 97% |
| Overexposed, severity 1 / 2 / 3 / 4 | 5% / 24% / 89% / 100% |

Levels where CNN accuracy drops more than 10 points: motion 4, Gaussian 4, dark 4, overexposed 3 and 4.
The refused good photos can be copied to `data/gate_refused_good/` (git-ignored) for a look.
10 of the 22 are `blast` (4.0% of the 251 blast test photos, against 1.0% of the other classes),
so the blur rule asks for more retakes of blast photos.

`blur_min = 219` (the motion-blur point) refuses every Gaussian-blur copy from severity 2 on,
although the CNN still reads them well (97% / 94%). We accepted this: a retake costs the
farmer less than a wrong diagnosis from a shaky photo. The other choice, 5.0, refuses almost
no good photos but misses nearly every motion-blurred one.

To re-measure: `python scripts/make_degraded.py`, then `python scripts/tune_gate.py`
(CNN results are cached in `data/gate_synthetic/`; `--fresh` runs them again).

### Known limitation

- **Motion blur:** Laplacian variance misses about 9% of the severely motion-blurred photos
  (severity 4), and the ones it misses are the worst for the CNN (58% correct). Motion blur
  smears in one direction only, so edges across the other direction stay sharp and keep the
  value high. Proposed fix for later (C7, Week 4): measure sharpness separately along x and
  y (for example with Sobel) and use the lower one.
- **Dark photos:** the synthetic dark photos (gamma) are gentler than real dusk photos:
  gamma keeps the highlights bright, so the dark thresholds may be too lenient for real ones.
- **No real phone photos measured yet.** All good photos come from one dataset with even
  light (mean brightness 91-164). When `data/gate_good_phone_photos/` exists,
  `scripts/tune_gate.py` reports how many of them would be refused.
