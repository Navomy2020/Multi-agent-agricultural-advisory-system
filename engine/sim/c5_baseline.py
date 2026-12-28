"""Day 12 (C5): snapshot of the engine's decisions on the hold-out half, current defaults.

Usage (from the repo root):  python -m engine.sim.c5_baseline

Written ONCE, before engine/engine.py got the C5 options, to
engine/reports/c5_baseline_holdout.csv.  engine/tests/test_c5.py re-runs the same cases
and compares every row, which shows that the options, when off, change nothing.  The
script refuses to overwrite the file: a snapshot made after the change proves nothing.
"""

from __future__ import annotations

import csv
from pathlib import Path

from engine_interface import EngineConfig

import engine  # noqa: F401  (puts docs/contracts on sys.path)
from engine.knowledge import InMemoryKnowledgeRepo
from engine.sim.c5_split import HOLDOUT, load_groups, source_photo, split_sources
from engine.sim.farmer import make_farmer
from engine.sim.harness import assign_stages, load_rows, run

ROOT = Path(__file__).resolve().parents[2]
BASELINE = ROOT / "engine" / "reports" / "c5_baseline_holdout.csv"
SEED, REPEATS = 42, 3
FARMERS = ("honest", "mistaken")
HEAD = ["set", "farmer", "image_id", "repeat", "decision", "reason", "final_disease", "final_top_prob",
        "questions_asked", "question_ids"]


def load_sets(repo) -> tuple[dict, dict[str, str]]:
    """({'clean': rows, 'hard': rows}, source photo -> half)."""
    ids = sorted(repo.diseases())
    rows = {"clean": assign_stages(load_rows(ROOT / "training" / "preds_test.csv", ids), SEED),
            "hard": assign_stages(load_rows(ROOT / "engine" / "reports" / "preds_hard.csv", ids), SEED)}
    half = split_sources(rows["clean"], rows["hard"], load_groups(ROOT / "training" / "splits.csv"))
    return rows, half


def snapshot() -> list[list[str]]:
    """Every hold-out case at the default EngineConfig and default engine."""
    repo = InMemoryKnowledgeRepo(ROOT / "knowledge" / "likelihoods.csv")
    rows, half = load_sets(repo)
    out = []
    for st, rs in rows.items():
        part = [r for r in rs if half[source_photo(r.image_id)] == HOLDOUT]
        for f in FARMERS:
            out += [[st, f, c.image_id, str(c.repeat), c.decision, c.reason, c.final_disease,
                     f"{c.final_top_prob:.9f}", str(c.questions_asked), c.question_ids]
                    for c in run(part, repo, EngineConfig(), make_farmer(f), REPEATS, SEED)]
    return out


def main() -> int:
    if BASELINE.exists():
        raise SystemExit(f"{BASELINE} exists; it must stay the pre-change snapshot")
    data = snapshot()
    with BASELINE.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(HEAD)
        w.writerows(data)
    print(f"{len(data)} runs saved to {BASELINE}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
