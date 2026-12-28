"""Day 12 (C5): one leak-free tuning / hold-out split for the clean AND the hard set.

``sweep.split_halves`` cuts each set on its own, so 152 of the 300 hard source photos
landed in the opposite half from their clean copy.  Here every SOURCE photo gets one half,
used for its clean copy and for all its degraded copies.  Near-duplicate photos
(``group_id`` in training/splits.csv) also stay together.

The split is stratified by disease class and by "has hard copies", so both halves get
the same class mix in both sets.  Seed 2026, fixed before any C5 result was looked at.
"""

from __future__ import annotations

import csv
import random
from collections import defaultdict
from collections.abc import Iterable
from pathlib import Path

SPLIT_SEED = 2026
TUNING, HOLDOUT = "tuning", "holdout"


def source_photo(image_id: str) -> str:
    """'100039__dark_s1.jpg' and '100039.jpg' -> '100039'."""
    return image_id.removesuffix(".jpg").split("__")[0]


def load_groups(path: Path) -> dict[str, str]:
    """source photo -> near-duplicate group id."""
    with Path(path).open(newline="", encoding="utf-8-sig") as f:
        return {source_photo(r["image_id"]): r["group_id"] for r in csv.DictReader(f)}


def split_sources(
    clean: Iterable, hard: Iterable, groups: dict[str, str], seed: int = SPLIT_SEED
) -> dict[str, str]:
    """source photo -> half.  ``clean`` and ``hard`` are rows with image_id and label.

    A photo without a group id is its own group.  A group whose photos have different
    labels is filed under its smallest label; it still goes to one half as a whole."""
    label = {}
    for r in [*clean, *hard]:
        s = source_photo(r.image_id)
        if label.setdefault(s, r.label) != r.label:
            raise ValueError(f"photo {s} has two labels")
    with_hard = {source_photo(r.image_id) for r in hard}
    members: dict[str, list[str]] = defaultdict(list)
    for s in label:
        members[f"g{groups[s]}" if s in groups else f"p{s}"].append(s)
    strata: dict[tuple[str, bool], list[str]] = defaultdict(list)
    for g, ss in members.items():
        strata[min(label[s] for s in ss), any(s in with_hard for s in ss)].append(g)
    half = {}
    for key in sorted(strata):
        gs = sorted(strata[key])
        random.Random(f"{seed}:c5split:{key[0]}:{key[1]}").shuffle(gs)
        for i, g in enumerate(gs):
            for s in members[g]:
                half[s] = TUNING if i % 2 == 0 else HOLDOUT
    return half
