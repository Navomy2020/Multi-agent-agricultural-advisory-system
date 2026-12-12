"""Day 4: confusion matrix and most-confused pairs of the CNN on the test split.

Reads training/preds_test.csv exactly as ``eval_c2.py`` does (same ``read_rows``
and ``argmax``), writes engine/reports/confusion_matrix.csv (rows = true class,
columns = predicted top-1) and prints a Markdown report.  "Predicted" is the CNN
alone, without the P_train correction.

Usage (from the repo root):
    python engine/scripts/confusion_pairs.py [--preds training/preds_test.csv]
"""

from __future__ import annotations

import argparse
import csv
import sys
from collections import Counter
from itertools import combinations
from pathlib import Path

from eval_c2 import ROOT, argmax, read_rows  # same directory

from engine.context import load_disease_ids

OUT = ROOT / "engine" / "reports" / "confusion_matrix.csv"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--preds", default=str(ROOT / "training" / "preds_test.csv"))
    a = ap.parse_args()

    diseases = sorted(load_disease_ids())
    rows = read_rows(Path(a.preds), diseases)
    n_true = Counter(y for y, _ in rows)
    cm = Counter((y, argmax(p)) for y, p in rows)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["true_class", *diseases])
        for t in diseases:
            w.writerow([t, *(cm[t, p] for p in diseases)])

    wrong = sum(c for (t, p), c in cm.items() if t != p)
    out = [f"Test images: {len(rows)}. Wrong top-1: {wrong}.\n"]

    # Both directions together.  Equal counts: the higher share of the two
    # classes' test images first, then the names.
    def key(pair: tuple[str, str]) -> tuple[float, float, tuple[str, str]]:
        x, y = pair
        c = cm[x, y] + cm[y, x]
        return (-c, -c / (n_true[x] + n_true[y]), pair)

    pairs = sorted((q for q in combinations(diseases, 2) if cm[q] + cm[q[::-1]]), key=key)
    out += ["| # | Pair (A / B) | Total | A seen as B | % of A | B seen as A | % of B |",
            "|---:|---|---:|---:|---:|---:|---:|"]
    for i, (x, y) in enumerate(pairs, 1):
        ab, ba = cm[x, y], cm[y, x]
        out.append(f"| {i} | {x} / {y} | {ab + ba} | {ab} of {n_true[x]} | {ab / n_true[x]:.1%} | "
                   f"{ba} of {n_true[y]} | {ba / n_true[y]:.1%} |")

    near: Counter[tuple[str, str]] = Counter()
    missed: Counter[tuple[str, str]] = Counter()
    for y, p in rows:
        top3 = sorted(p, key=lambda d: (-p[d], d))[:3]
        if y != top3[0]:
            (near if y in top3 else missed)[y, top3[0]] += 1
    for name, table in (("True class in top-3 but not top-1", near),
                        ("True class not in top-3", missed)):
        out += [f"\n{name}: {sum(table.values())} images\n",
                "| True class | Predicted top-1 | Count |", "|---|---|---:|"]
        out += [f"| {t} | {p} | {c} |"
                for (t, p), c in sorted(table.items(), key=lambda kv: (-kv[1], kv[0]))]

    sys.stdout.reconfigure(encoding="utf-8")
    print("\n".join(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
