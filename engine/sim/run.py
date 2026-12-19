"""C4 command line: simulate farmers answering the real engine on test images.

Usage (from the repo root):
    python -m engine.sim.run --farmer honest --n 50 --repeats 20 --seed 42

Prints the metrics as Markdown and writes one row per case to
engine/reports/sim_<farmer>_<YYYY-MM-DD>.csv.

Knowledge comes from B's likelihoods CSV (and questions.csv beside it for the
crop stages).  The engine has no database-backed repo (A owns that), so the
seeded DB is not read.
"""

from __future__ import annotations

import argparse
import csv
import sys
from dataclasses import asdict, fields
from datetime import date
from pathlib import Path

from engine_interface import EngineConfig

import engine  # noqa: F401  (puts docs/contracts on sys.path)
from engine.knowledge import InMemoryKnowledgeRepo
from engine.sim.farmer import make_farmer
from engine.sim.harness import CaseResult, assign_stages, load_rows, run, sample_rows
from engine.sim.metrics import report

ROOT = Path(__file__).resolve().parents[2]


def write_csv(results: list[CaseResult], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=[fl.name for fl in fields(CaseResult)])
        w.writeheader()
        for r in results:
            row = asdict(r)
            row["final_top_prob"] = f"{r.final_top_prob:.6f}"
            w.writerow(row)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--farmer", choices=["honest", "unsure", "mistaken"], required=True)
    ap.add_argument("--n", type=int, default=50, help="images (seeded sample); 0 = all")
    ap.add_argument("--repeats", type=int, default=20)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--x", type=float, default=0.3, help="unsure: P(not_sure)")
    ap.add_argument("--y", type=float, default=0.2, help="mistaken: P(wrong option)")
    ap.add_argument("--likelihoods", type=Path, default=ROOT / "knowledge" / "likelihoods.csv")
    ap.add_argument("--preds", type=Path, default=ROOT / "training" / "preds_test.csv")
    ap.add_argument("--out-dir", type=Path, default=ROOT / "engine" / "reports")
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]

    repo = InMemoryKnowledgeRepo(a.likelihoods)
    cfg = EngineConfig()
    farmer = make_farmer(a.farmer, x=a.x, y=a.y)
    rows = assign_stages(sample_rows(load_rows(a.preds, sorted(repo.diseases())), a.n, a.seed), a.seed)
    results = run(rows, repo, cfg, farmer, a.repeats, a.seed)

    param = {"unsure": f", x = {a.x}", "mistaken": f", y = {a.y}"}.get(a.farmer, "")
    print(report(results, f"Farmer: {a.farmer}{param}; seed {a.seed}, {a.repeats} repeats"))
    out = a.out_dir / f"sim_{a.farmer}_{date.today().isoformat()}.csv"
    write_csv(results, out)
    print(f"\nSaved {len(results)} rows to {out.relative_to(ROOT) if out.is_relative_to(ROOT) else out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
