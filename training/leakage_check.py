"""
leakage_check.py - Step 2: is the test score inflated by train/test near-duplicates?

make_split.py already grouped pHash near-duplicates (threshold 4) so a group never spans
two splits. This script is an INDEPENDENT audit that is stricter than the split itself:

  1. Group integrity   : no group_id appears in more than one split; no image id in two splits.
  2. pHash sweep       : for each test image, Hamming distance to its nearest TRAIN image;
                         how many test images have a train neighbour at <= 4, 8, 12, 16 bits.
  3. Colour-thumbnail  : a different feature (16x16 RGB, cosine). Catches crops / re-exports
                         that pHash can miss.
  4. Does it matter?   : with --preds (from eval_onnx.py --save-preds), compares accuracy on
                         test images that have a close train neighbour vs the rest.
                         If accuracy is clearly higher on near-duplicates, the headline
                         score is inflated; if equal, leakage is not driving it.

Usage (from training/):
    python eval_onnx.py --save-preds preds_test.csv
    python leakage_check.py --preds preds_test.csv
Writes leakage_pairs.csv (the closest test/train pairs) so you can open and eyeball them.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image


def phash_bits(path: str) -> np.ndarray:
    import imagehash

    with Image.open(path) as im:
        return imagehash.phash(im.convert("RGB"), hash_size=8).hash.flatten().astype(np.uint8)


def thumb(path: str) -> np.ndarray:
    with Image.open(path) as im:
        v = np.asarray(im.convert("RGB").resize((16, 16), Image.BILINEAR), dtype=np.float32).ravel()
    v -= v.mean()
    return v / (np.linalg.norm(v) + 1e-8)


def features(paths: list[str], cache: Path):
    """(phash bits [N,64], thumbnails [N,768]); cached by path."""
    from tqdm import tqdm

    if cache.exists():
        z = np.load(cache, allow_pickle=True)
        if list(z["paths"]) == paths:
            return z["bits"], z["thumbs"]
    bits, thumbs = [], []
    for p in tqdm(paths, desc="Hashing"):
        bits.append(phash_bits(p))
        thumbs.append(thumb(p))
    bits, thumbs = np.stack(bits), np.stack(thumbs)
    np.savez(cache, paths=np.array(paths, dtype=object), bits=bits, thumbs=thumbs)
    return bits, thumbs


def nearest(query_bits, ref_bits, query_th, ref_th, chunk=512):
    """For each query: min Hamming distance + index, max cosine + index, over the reference set."""
    qb, rb = query_bits.astype(np.float32), ref_bits.astype(np.float32)
    ro = rb.sum(1)
    hd, hi, cs, ci = [], [], [], []
    for s in range(0, len(qb), chunk):
        d = qb[s:s + chunk].sum(1)[:, None] + ro[None, :] - 2.0 * (qb[s:s + chunk] @ rb.T)
        hi.append(d.argmin(1)); hd.append(d.min(1))
        c = query_th[s:s + chunk] @ ref_th.T
        ci.append(c.argmax(1)); cs.append(c.max(1))
    return (np.concatenate(hd).astype(int), np.concatenate(hi),
            np.concatenate(cs), np.concatenate(ci))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--splits", default="splits.csv")
    ap.add_argument("--data-dir", default="data/paddy")
    ap.add_argument("--target", default="test", choices=["val", "test"], help="split to audit against train")
    ap.add_argument("--preds", default="", help="CSV from eval_onnx.py --save-preds (for the accuracy comparison)")
    ap.add_argument("--cos", type=float, default=0.98, help="thumbnail cosine counted as 'very similar'")
    ap.add_argument("--top-pairs", type=int, default=40)
    a = ap.parse_args()

    df = pd.read_csv(a.splits)

    print("== 1. Group / id integrity ==")
    span = df.groupby("group_id")["split"].nunique()
    n_bad = int((span > 1).sum())
    n_dup_id = int(df["image_id"].duplicated().sum())
    print(f"groups spanning >1 split : {n_bad}   (must be 0)")
    print(f"repeated image_id rows   : {n_dup_id}   (must be 0)")

    tr = df[df["split"] == "train"].reset_index(drop=True)
    te = df[df["split"] == a.target].reset_index(drop=True)
    root = Path(a.data_dir)
    all_df = pd.concat([tr, te], ignore_index=True)
    bits, thumbs = features([str(root / p) for p in all_df["path"]], Path("leakage_feature_cache.npz"))
    trb, teb = bits[:len(tr)], bits[len(tr):]
    trt, tet = thumbs[:len(tr)], thumbs[len(tr):]

    hd, hi, cs, ci = nearest(teb, trb, tet, trt)

    print(f"\n== 2. pHash: nearest TRAIN image for each of {len(te)} {a.target} images ==")
    print("(make_split.py grouped at <=4, so anything at <=4 would be a bug)")
    for t in (0, 4, 8, 12, 16):
        n = int((hd <= t).sum())
        print(f"  Hamming <= {t:>2}: {n:>4}  ({n / len(te):.1%})")

    print(f"\n== 3. Colour thumbnail cosine (>= {a.cos}) ==")
    n_cos = int((cs >= a.cos).sum())
    print(f"  {n_cos} images ({n_cos / len(te):.1%}) have a very similar train image")
    same_label = float((te["label"].to_numpy() == tr["label"].to_numpy()[hi]).mean())
    print(f"  nearest-by-pHash train image shares the label for {same_label:.1%} of {a.target} images"
          " (expected, same-class photos look alike; the rate at close distances matters)")

    close = (hd <= 12) | (cs >= a.cos)
    pairs = pd.DataFrame({
        "target_path": te["path"], "target_label": te["label"],
        "train_path": tr["path"].to_numpy()[hi], "train_label": tr["label"].to_numpy()[hi],
        "phash_dist": hd, "thumb_cos": cs.round(4), "close": close,
    }).sort_values(["phash_dist", "thumb_cos"], ascending=[True, False])
    pairs.head(a.top_pairs).to_csv("leakage_pairs.csv", index=False)
    print(f"\nwrote leakage_pairs.csv ({a.top_pairs} closest pairs): open both images of the top rows.")

    print("\n== 4. Does it matter? accuracy on close vs distinct images ==")
    if a.preds:
        p = pd.read_csv(a.preds)
        m = te[["path"]].merge(p[["path", "correct"]], on="path", how="left")
        if m["correct"].isna().any():
            print("  preds CSV does not cover every audited image; run eval_onnx.py on the full split")
        else:
            acc = m["correct"].to_numpy(bool)
            print(f"  close   (pHash<=12 or cos>={a.cos}): n={int(close.sum()):>4}  accuracy={acc[close].mean() if close.any() else float('nan'):.4f}")
            print(f"  distinct                           : n={int((~close).sum()):>4}  accuracy={acc[~close].mean():.4f}")
            print("  Similar accuracy -> leakage is not inflating the score.\n"
                  "  Clearly higher on 'close' -> the headline number is optimistic; report the 'distinct' one.")
    else:
        print("  skipped (pass --preds preds_test.csv)")

    print("\nVERDICT:", "FAIL (split is leaky)" if n_bad or n_dup_id or (hd <= 4).any()
          else "split integrity OK; read sections 2-4 for residual similarity")


if __name__ == "__main__":
    main()
