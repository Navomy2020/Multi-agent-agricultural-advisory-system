"""Check that the backend's predict() gives the same answers as training/eval_onnx.py.

Takes 20 test photos (2 per class), runs both on each, prints a table with the
OOD energy values, and measures the speed of predict() on the CPU.
PASS = same top-1 on all photos and no probability differs by more than 0.01.

Run from the repository root (needs the Kaggle photos in training/data/paddy):

    uv pip install --python .venv pandas tqdm      # once; eval_onnx.py uses them
    .venv/Scripts/python scripts/compare_onnx.py   # Windows
    .venv/bin/python scripts/compare_onnx.py       # Linux / macOS
"""

import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "training")]

import eval_onnx
from app.ml.classifier import Classifier

MODEL_DIR = ROOT / "disease_classifier_v1"
DATA_DIR = ROOT / "training/data/paddy"
PER_CLASS = 2
MAX_PROB_DIFF = 0.01
SLOW_SECONDS = 2.0


def main() -> int:
    splits = pd.read_csv(ROOT / "training/splits.csv")
    test = splits[splits["split"] == "test"]
    rows = test.groupby("label").sample(PER_CLASS, random_state=0)  # random_state: same photos every run
    paths = [DATA_DIR / p for p in rows["path"]]

    session, pre, names, temperature = eval_onnx.load_model(MODEL_DIR)
    ref_probs = eval_onnx.predict_paths([str(p) for p in paths], session, pre, temperature)

    classifier = Classifier(MODEL_DIR / "model.onnx")
    photos = [p.read_bytes() for p in paths]
    classifier.predict(photos[0])  # warm-up: the first run is slower and not typical

    print(f"\n{'image':<12}{'true label':<26}{'ref top-1':<26}{'my top-1':<26}{'max diff':>9}{'energy':>9}")
    failed, seconds, energies = 0, [], []
    for path, label, photo, ref in zip(paths, rows["label"], photos, ref_probs, strict=True):
        start = time.perf_counter()
        mine = classifier.predict(photo)
        seconds.append(time.perf_counter() - start)
        energies.append(mine.energy)

        ref_top1, my_top1 = names[ref.argmax()], mine.top3[0]["disease_id"]
        diff = max(abs(mine.probs[name] - ref[i]) for i, name in enumerate(names))
        ok = my_top1 == ref_top1 and diff <= MAX_PROB_DIFF
        failed += not ok
        flag = "" if ok else "  <-- FAIL"
        print(f"{path.name:<12}{label:<26}{ref_top1:<26}{my_top1:<26}{diff:>9.1e}{mine.energy:>9.3f}{flag}")

    print(f"\nenergy: min {min(energies):.3f}, median {np.median(energies):.3f}, max {max(energies):.3f}")
    average = float(np.mean(seconds))
    print(f"speed:  average {average:.3f} s, slowest {max(seconds):.3f} s over {len(seconds)} runs (CPU)")
    if average > SLOW_SECONDS:
        print(f"WARNING: predict() takes more than {SLOW_SECONDS:g} seconds on average.")
    print(f"{'FAIL' if failed else 'PASS'}: {len(paths) - failed} of {len(paths)} photos match eval_onnx.py")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
