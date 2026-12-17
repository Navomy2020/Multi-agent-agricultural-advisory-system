"""Measure the input gate and the CNN on good and degraded photos, and propose thresholds.

Inputs
  good       every test-set photo of training/splits.csv (training/data/paddy): gate only
  synthetic  data/gate_synthetic/manifest.csv, made by scripts/make_degraded.py:
             300 test photos + motion / gaussian / dark / overexposed copies, severity 1-4:
             gate AND CNN (predict), so we see where the CNN starts to fail
  phone      data/gate_good_phone_photos/ if it exists (good phone photos, not rice): gate only

How thresholds are proposed
  1. A (type, severity) level is "harmful" when CNN top-1 accuracy there is more than
     10 points below the accuracy on the original photos.
  2. Each rule (blur_min for motion + gaussian, mean_min and dark_share_max for dark,
     mean_max and bright_share_max for overexposed) is put at the point where CNN
     accuracy drops: the originals and all copies of one degradation type are sorted by
     the measured value from good to bad, a window of 100 photos slides along them, and
     the threshold is the middle of the first window whose accuracy is more than 10
     points below the originals. A rule covering two types (blur) takes the stricter one.
     If accuracy never drops that far, the rule is set at the most extreme good photo.
  3. If all rules together refuse 2% or more of the good test photos, the rule that
     refuses most good photos is loosened step by step until the total is under 2%.

It only prints. Copy the thresholds into backend/app/ml/gate_config.yaml yourself.
The synthetic photos are for the gate only: never report CNN accuracy from them.

Run from the repository root (CNN results are cached; --fresh measures everything again):

    .venv/Scripts/python scripts/tune_gate.py            # Windows
    .venv/bin/python scripts/tune_gate.py                # Linux / macOS
"""

import csv
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.ml import gate
from app.ml.classifier import (
    Classifier,
    ImageTooLargeError,
    InvalidImageError,
    decode_image,
)

GOOD_DIR = ROOT / "training/data/paddy"
SYNTH_DIR = ROOT / "data/gate_synthetic"
PHONE_DIR = ROOT / "data/gate_good_phone_photos"
MODEL = ROOT / "disease_classifier_v1/model.onnx"
MAX_GOOD_REJECT = 0.02  # all rules together refuse under 2% of good test photos
HARMFUL_DROP = 0.10  # accuracy more than 10 points below the originals = harmful
WINDOW = 100  # photos per sliding window when looking for the accuracy drop
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png"}
TYPES = ["original", "motion", "gaussian", "dark", "overexposed"]
FIELDS = ["blur", "mean", "dark_share", "bright_share"]
# rule -> (measured field, side refused, degradation types it is meant to catch)
RULES = {
    "blur_min": ("blur", "low", {"motion", "gaussian"}),
    "mean_min": ("mean", "low", {"dark"}),
    "dark_share_max": ("dark_share", "high", {"dark"}),
    "mean_max": ("mean", "high", {"overexposed"}),
    "bright_share_max": ("bright_share", "high", {"overexposed"}),
}


def load(path: Path, size: int):
    """The same decoding (and EXIF turning) the server uses."""
    return decode_image(path.read_bytes(), min_side=size)


def measure_dir(paths: list[Path], config: dict) -> tuple[list[Path], list[gate.Measurements]]:
    kept, out = [], []
    for path in paths:
        try:
            out.append(gate.measure(load(path, config["measure"]["size"]), config))
            kept.append(path)
        except (InvalidImageError, ImageTooLargeError) as exc:
            print(f"  skipped {path.name}: {exc}")
    return kept, out


def measure_synthetic(config: dict, fresh: bool) -> list[dict]:
    """Gate values + whether the CNN's top-1 is right, for every manifest row. Cached."""
    m = config["measure"]
    cache = SYNTH_DIR / f"results_size{m['size']}_black{m['near_black']}_white{m['near_white']}.csv"
    with open(SYNTH_DIR / "manifest.csv", newline="", encoding="utf-8") as f:
        manifest = list(csv.DictReader(f))
    if cache.exists() and not fresh:
        with open(cache, newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        if len(rows) == len(manifest):
            print(f"Using cached results {cache.name} (--fresh to measure again)")
            for r in rows:
                r["severity"] = int(r["severity"])
                r["correct"] = r["correct"] == "True"
                for k in FIELDS:
                    r[k] = float(r[k])
            return rows

    classifier = Classifier(MODEL)
    rows = []
    for i, row in enumerate(manifest):
        path = ROOT / row["file"]
        x = gate.measure(load(path, m["size"]), config)
        top1 = classifier.predict(path.read_bytes()).top3[0]["disease_id"]
        rows.append({**row, "severity": int(row["severity"]), "top1": top1,
                     "correct": top1 == row["label"], **{k: getattr(x, k) for k in FIELDS}})
        if (i + 1) % 500 == 0:
            print(f"  {i + 1} / {len(manifest)}")
    with open(cache, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return rows


def as_measurements(rows: list[dict]) -> list[gate.Measurements]:
    return [gate.Measurements(**{k: r[k] for k in FIELDS}) for r in rows]


def verdict(v: gate.Measurements, t: dict) -> str | None:
    """Same rules as gate.check(), on values that were already measured."""
    if v.mean < t["mean_min"] or v.dark_share > t["dark_share_max"]:
        return gate.DARK
    if v.mean > t["mean_max"] or v.bright_share > t["bright_share_max"]:
        return gate.OVEREXPOSED
    if v.blur < t["blur_min"]:
        return gate.BLURRY
    return None


def refused_by_rule(values: np.ndarray, side: str, t: float) -> np.ndarray:
    return values < t if side == "low" else values > t


def drop_point(rows: list[dict], field: str, side: str, base_acc: float) -> float | None:
    """Middle of the first WINDOW photos (sorted good to bad) whose accuracy drops clearly."""
    rows = sorted(rows, key=lambda r: r[field], reverse=(side == "low"))
    correct = np.array([r["correct"] for r in rows], dtype=float)
    window_acc = np.convolve(correct, np.ones(WINDOW) / WINDOW, mode="valid")
    below = np.flatnonzero(window_acc < base_acc - HARMFUL_DROP)
    if len(below) == 0:
        return None
    return float(rows[below[0] + WINDOW // 2][field])


def group(rows: list[dict]) -> dict[tuple[str, int], list[dict]]:
    out = defaultdict(list)
    for r in rows:
        out[(r["type"], r["severity"])].append(r)
    return dict(sorted(out.items(), key=lambda kv: (TYPES.index(kv[0][0]), kv[0][1])))


def accuracy(rows: list[dict]) -> float:
    return sum(r["correct"] for r in rows) / len(rows) if rows else float("nan")


def propose(good: list[gate.Measurements], levels: dict, base_acc: float) -> tuple[dict, list[str]]:
    notes, t = [], {}
    originals = levels[("original", 0)]
    for rule, (field, side, types) in RULES.items():
        points = {}
        for kind in sorted(types):
            copies = [r for (k, _), rows in levels.items() if k == kind for r in rows]
            point = drop_point(originals + copies, field, side, base_acc)
            if point is not None:
                points[kind] = point
        if points:
            t[rule] = max(points.values()) if side == "low" else min(points.values())  # the stricter
            notes.append(f"{rule}: accuracy drops at " + ", ".join(f"{k} {v:.4g}" for k, v in points.items()))
        else:
            good_x = np.array([getattr(v, field) for v in good])
            t[rule] = float(good_x.min() if side == "low" else good_x.max())
            notes.append(f"{rule}: accuracy never drops 10 points, set at the most extreme good test photo")
    # Keep all rules together under 2% of good photos refused.
    while sum(verdict(v, t) is not None for v in good) / len(good) >= MAX_GOOD_REJECT:
        own = {rule: refused_by_rule(np.array([getattr(v, f) for v in good]), side, t[rule]).sum()
               for rule, (f, side, _) in RULES.items()}
        rule = max(own, key=own.get)
        field, side, _ = RULES[rule]
        x = np.sort([getattr(v, field) for v in good])
        refused = x[x < t[rule]] if side == "low" else x[x > t[rule]]
        nearest = refused.max() if side == "low" else refused.min()  # free the closest refused photo
        t[rule] = float(nearest - 1e-9 if side == "low" else nearest + 1e-9)
        notes.append(f"{rule}: loosened to {t[rule]:.4g} to stay under 2% good refused")
    return t, notes


def main() -> int:
    fresh = "--fresh" in sys.argv
    config = gate.load_config()
    print(f"measure settings: {config['measure']}")

    with open(ROOT / "training/splits.csv", newline="", encoding="utf-8") as f:
        good_paths = [GOOD_DIR / row["path"] for row in csv.DictReader(f) if row["split"] == "test"]
    print(f"Measuring {len(good_paths)} good test photos (gate only) ...")
    _, good = measure_dir(good_paths, config)

    if not (SYNTH_DIR / "manifest.csv").exists():
        print(f"No {SYNTH_DIR / 'manifest.csv'}: run scripts/make_degraded.py first")
        return 1
    print("Measuring synthetic photos (gate + CNN) ...")
    levels = group(measure_synthetic(config, fresh))
    base_acc = accuracy(levels[("original", 0)])
    harmful = {k for k, rows in levels.items() if k[0] != "original" and accuracy(rows) < base_acc - HARMFUL_DROP}

    print("\nMedian gate values and CNN top-1 accuracy per degradation (synthetic, 300 photos each)")
    head = f"  {'type':<12}{'sev':>4}{'param':>24}{'blur':>9}{'mean':>7}{'dark':>8}{'bright':>8}{'acc':>7}{'drop':>7}"
    print(head)
    for (kind, sev), rows in levels.items():
        med = {k: np.median([r[k] for r in rows]) for k in FIELDS}
        acc = accuracy(rows)
        mark = "  harmful" if (kind, sev) in harmful else ""
        print(f"  {kind:<12}{sev:>4}{rows[0]['param']:>24}{med['blur']:>9.0f}{med['mean']:>7.1f}"
              f"{med['dark_share']:>8.3f}{med['bright_share']:>8.3f}{acc:>7.1%}{(base_acc - acc) * 100:>6.1f}p{mark}")

    t, notes = propose(good, levels, base_acc)
    print("\nProposed thresholds:")
    for key, value in t.items():
        print(f"  {key}: {value:.4g}")
    for note in notes:
        print(f"  note: {note}")

    good_v = [verdict(v, t) for v in good]
    n_ref = sum(r is not None for r in good_v)
    print(f"\nGood test photos refused: {n_ref} of {len(good)} ({n_ref / len(good):.1%})   "
          + "  ".join(f"{r}: {good_v.count(r)}" for r in gate.REASONS))

    print("\nPer degradation with these thresholds")
    print(f"  {'type':<12}{'sev':>4}{'refused':>9}{'acc all':>9}{'acc passed':>12}   reasons")
    for (kind, sev), rows in levels.items():
        v = [verdict(m, t) for m in as_measurements(rows)]
        passed = [r for r, x in zip(rows, v, strict=True) if x is None]
        refused = len(rows) - len(passed)
        reasons = "  ".join(f"{r.split('.')[1]}:{v.count(r)}" for r in gate.REASONS if v.count(r))
        print(f"  {kind:<12}{sev:>4}{refused / len(rows):>9.0%}{accuracy(rows):>9.1%}"
              f"{accuracy(passed):>12.1%}   {reasons}")

    if PHONE_DIR.exists():
        phone_paths = sorted(p for p in PHONE_DIR.glob("*") if p.suffix.lower() in IMAGE_SUFFIXES)
        phone_paths, phone = measure_dir(phone_paths, config)
        pv = [verdict(v, t) for v in phone]
        n = sum(r is not None for r in pv)
        print(f"\nGood phone photos ({PHONE_DIR.name}): refused {n} of {len(phone)}   "
              + "  ".join(f"{r}: {pv.count(r)}" for r in gate.REASONS))
        for path, v, r in zip(phone_paths, phone, pv, strict=True):
            print(f"  {path.name:<32}{v.blur:>9.1f}{v.mean:>8.1f}{v.dark_share:>7.3f}{v.bright_share:>8.3f}  {r or 'PASS'}")
    else:
        print(f"\n{PHONE_DIR} does not exist: no phone photos measured")
    return 0


if __name__ == "__main__":
    sys.exit(main())
