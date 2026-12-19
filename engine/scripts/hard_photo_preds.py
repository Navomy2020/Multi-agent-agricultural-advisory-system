"""Day 10: CNN probabilities for the "hard photos" (gate-passing synthetic copies).

Usage (from the repo root):
    python engine/scripts/hard_photo_preds.py [--workers 4]

Reads data/gate_synthetic/manifest.csv (made by scripts/make_degraded.py), keeps every
degraded copy that passes backend/app/ml/gate.py, runs the classifier and writes
engine/reports/preds_hard.csv in the same layout as training/preds_test.csv
(image_id, label, p_<class>...).  ``Classifier.predict`` already returns
softmax(logits / T); T is never applied again here.
The "original" rows of the manifest are skipped: they are the clean set.
"""

from __future__ import annotations

import argparse
import csv
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
OUT = ROOT / "engine" / "reports" / "preds_hard.csv"

_clf = None


def _work(row: dict) -> dict | None:
    global _clf
    from app.ml import gate
    from app.ml.classifier import Classifier

    if _clf is None:
        _clf = Classifier(ROOT / "disease_classifier_v1" / "model.onnx")
    data = (ROOT / row["file"]).read_bytes()
    img = _clf._decode(data)
    if not gate.check(img).passed:
        return None
    probs = _clf._predict_image(img).probs
    stem = Path(row["file"]).stem
    return {"image_id": f"{stem}.jpg", "label": row["label"], "type": row["type"],
            "severity": row["severity"], **{f"p_{c}": f"{p:.8f}" for c, p in probs.items()}}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    with (ROOT / "data" / "gate_synthetic" / "manifest.csv").open(newline="", encoding="utf-8") as f:
        todo = [r for r in csv.DictReader(f) if r["type"] != "original"]
    with ProcessPoolExecutor(a.workers) as pool:
        out = [r for r in pool.map(_work, todo, chunksize=20) if r]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]))
        w.writeheader()
        w.writerows(out)
    print(f"{len(todo)} degraded copies, {len(out)} pass the gate, written to {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
