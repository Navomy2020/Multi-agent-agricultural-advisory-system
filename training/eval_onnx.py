"""
eval_onnx.py - Step 1: reproduce the reported test metrics from the exported ONNX model.

Runs disease_classifier_v1/model.onnx on a split of splits.csv using ONLY the files in the
model folder (preprocess.json, class_names.json, temperature.json), exactly as the FastAPI
server will, and compares the result with metrics.json.

Usage (from the training/ folder):
    python eval_onnx.py                          # test split, full model folder default
    python eval_onnx.py --split val --limit 200  # quick run
    python eval_onnx.py --save-preds preds_test.csv
    python eval_onnx.py --save-preds preds_test.csv --save-probs
        (adds one column p_<class> per class: the full temperature-scaled softmax,
         needed by engine/scripts/eval_c2.py)
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image


def load_model(model_dir: Path):
    import onnxruntime as ort

    sess = ort.InferenceSession(str(model_dir / "model.onnx"), providers=["CPUExecutionProvider"])
    pre = json.loads((model_dir / "preprocess.json").read_text())
    names = json.loads((model_dir / "class_names.json").read_text())
    temp = json.loads((model_dir / "temperature.json").read_text())["temperature"]
    return sess, pre, names, temp


def preprocess(img: Image.Image, pre: dict) -> np.ndarray:
    """preprocess.json -> float32 [3,H,W]. Same steps as GUIDE.md section 9."""
    img = img.convert("RGB")
    s = pre["resize_shorter_side_to"]
    w, h = img.size
    r = s / min(w, h)
    img = img.resize((round(w * r), round(h * r)), Image.BILINEAR)
    w, h = img.size
    c = pre["center_crop"]
    left, top = (w - c) // 2, (h - c) // 2
    x = np.asarray(img.crop((left, top, left + c, top + c)), dtype=np.float32) / 255.0
    x = (x - np.array(pre["mean"], dtype=np.float32)) / np.array(pre["std"], dtype=np.float32)
    return x.transpose(2, 0, 1).astype(np.float32)


def softmax(logits: np.ndarray) -> np.ndarray:
    z = logits - logits.max(axis=1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=1, keepdims=True)


def predict_paths(paths: list[str], sess, pre: dict, temp: float, batch: int = 16) -> np.ndarray:
    """Return calibrated probabilities [N, n_classes]."""
    from tqdm import tqdm

    out = []
    for i in tqdm(range(0, len(paths), batch), desc="ONNX inference"):
        xs = []
        for p in paths[i:i + batch]:
            with Image.open(p) as im:
                xs.append(preprocess(im, pre))
        logits = sess.run(None, {pre["input_name"]: np.stack(xs)})[0]
        out.append(softmax(logits / temp))
    return np.concatenate(out)


def ece(probs: np.ndarray, labels: np.ndarray, n_bins: int = 15) -> float:
    conf, pred = probs.max(1), probs.argmax(1)
    acc = (pred == labels).astype(float)
    edges = np.linspace(0, 1, n_bins + 1)
    total = 0.0
    for lo, hi in zip(edges[:-1], edges[1:]):
        m = (conf > lo) & (conf <= hi)
        if m.any():
            total += m.mean() * abs(acc[m].mean() - conf[m].mean())
    return float(total)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model-dir", default="../disease_classifier_v1")
    ap.add_argument("--splits", default="splits.csv")
    ap.add_argument("--data-dir", default="data/paddy")
    ap.add_argument("--split", default="test", choices=["train", "val", "test"])
    ap.add_argument("--limit", type=int, default=0, help="only the first N images (0 = all)")
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--save-preds", default="", help="write per-image predictions to this CSV")
    ap.add_argument("--save-probs", action="store_true",
                    help="with --save-preds: also write p_<class> columns (full calibrated softmax)")
    a = ap.parse_args()
    if a.save_probs and not a.save_preds:
        ap.error("--save-probs needs --save-preds")

    from sklearn.metrics import classification_report, f1_score

    model_dir = Path(a.model_dir)
    sess, pre, names, temp = load_model(model_dir)
    df = pd.read_csv(a.splits)
    df = df[df["split"] == a.split].reset_index(drop=True)
    if a.limit:
        df = df.sample(n=min(a.limit, len(df)), random_state=0).reset_index(drop=True)

    unknown = set(df["label"]) - set(names)
    assert not unknown, f"labels not in class_names.json: {unknown}"
    labels = df["label"].map({n: i for i, n in enumerate(names)}).to_numpy()
    paths = [str(Path(a.data_dir) / p) for p in df["path"]]

    probs = predict_paths(paths, sess, pre, temp, a.batch)
    pred = probs.argmax(1)
    top3 = np.mean([l in np.argsort(-p)[:3] for p, l in zip(probs, labels)])
    res = {
        "top1": float(np.mean(pred == labels)),
        "top3": float(top3),
        "macro_f1": float(f1_score(labels, pred, average="macro")),
        "ece": ece(probs, labels),
    }

    print(f"\n{a.split} split, n={len(df)}, T={temp:.4f}")
    print(classification_report(labels, pred, target_names=names, digits=4))

    ref_path = model_dir / "metrics.json"
    if ref_path.exists() and a.split == "test" and not a.limit:
        ref = json.loads(ref_path.read_text())["test"]
        print("metric      reproduced   reported    diff")
        ok = True
        for k in ("top1", "top3", "macro_f1", "ece"):
            d = res[k] - ref[k]
            tol = 0.005 if k != "ece" else 0.01
            flag = "" if abs(d) <= tol else "   <-- CHECK"
            ok &= abs(d) <= tol
            print(f"{k:<10} {res[k]:>10.4f} {ref[k]:>10.4f} {d:>+9.4f}{flag}")
        print("\nPASS: reproduces the reported test metrics." if ok else
              "\nFAIL: differs from metrics.json. Check preprocessing, class order, temperature.")
    else:
        for k, v in res.items():
            print(f"{k:<10} {v:.4f}")

    if a.save_preds:
        out = df[["image_id", "label", "path"]].copy()
        out["pred"] = [names[i] for i in pred]
        out["confidence"] = probs.max(1)
        out["correct"] = pred == labels
        if a.save_probs:
            for i, n in enumerate(names):
                out[f"p_{n}"] = probs[:, i]
        out.to_csv(a.save_preds, index=False)
        print(f"saved {a.save_preds}")


if __name__ == "__main__":
    main()
