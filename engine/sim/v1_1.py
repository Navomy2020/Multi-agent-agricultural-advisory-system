"""Day 13: engine v1.0 vs v1.1 on the C5 hold-out half.

Usage (from the repo root):  python -m engine.sim.v1_1 [--repeats 20] [--workers 8]

v1.0 = the contract's default EngineConfig (confirm_threshold 0.85); the engine then labelled
itself "krishimitra-engine-0.2".  v1.1 = engine/config/recommended_thresholds.yaml.  Both use
the same decision code with the two C5 options off, so only the thresholds differ.

Split (seed 2026), farmer and stage seed (42), repeats and photos are those of C5.  T is never
applied (the CSVs hold softmax(logits / T)).  Each row is also compared with the stored C5
sweep.  Writes engine/reports/v1_1_results.json; no c5_* file is written.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path

import engine  # noqa: F401  (puts docs/contracts on sys.path)
from engine_interface import EngineConfig

from engine.context import CONFIG_DIR, parse_simple_yaml
from engine.engine import ENGINE_VERSION
from engine.sim.c5 import FARMERS, OUT, Variant, run_counts
from engine.sim.c5_baseline import SEED
from engine.sim.c5_split import HOLDOUT, SPLIT_SEED
from engine.sim.sweep import SETS

RECOMMENDED = CONFIG_DIR / "recommended_thresholds.yaml"


@dataclass(frozen=True)
class Thresholds:
    """The four values of backend/app/engine_config.yaml."""

    confirm_threshold: float
    max_questions: int
    min_info_gain_bits: float
    ood_max_prob: float

    def cfg(self) -> EngineConfig:
        return EngineConfig(**asdict(self))


def load_recommended(path: Path = RECOMMENDED) -> Thresholds:
    """A missing or unknown key raises TypeError."""
    return Thresholds(**parse_simple_yaml(path.read_text("utf-8")))


def contract_defaults() -> Thresholds:
    d = EngineConfig()
    return Thresholds(d.confirm_threshold, d.max_questions, d.min_info_gain_bits, d.ood_max_prob)


def c5_row(t: Thresholds, st: str, farmer: str) -> dict[str, int] | None:
    """The same setting in c5_sweep.csv (hold-out half, 20 repeats, 3 questions)."""
    if t.max_questions != 3:
        return None
    with (OUT / "c5_sweep.csv").open(newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if (r["half"], r["set"], r["farmer"]) == (HOLDOUT, st, farmer) and (
                float(r["confirm"]), float(r["gain"]), float(r["ood"])
            ) == (t.confirm_threshold, t.min_info_gain_bits, t.ood_max_prob):
                skip = ("half", "set", "farmer", "confirm", "gain", "ood")
                return {k: int(v) for k, v in r.items() if k not in skip}
    return None


def pct(a: int, b: int) -> str:
    return f"{100 * a / b:.2f}% ({a} of {b})"


def table(rows: list[dict]) -> str:
    out = ["| photos | farmer | engine | confirmed answers that are right | escalated | average questions "
           "| confident-wrong photos (0 questions) |", "|---|---|---|---|---|---|---|"]
    for r in rows:
        out.append(f"| {r['set']} | {r['farmer']} | {r['engine']} | {pct(r['right'], r['confirmed'])} "
                   f"| {pct(r['escalated'], r['runs'])} | {r['questions'] / r['runs']:.2f} "
                   f"({r['questions']} in {r['runs']} runs) | {r['wrong0_images']} of {r['images']} |")
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repeats", type=int, default=20)
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args(argv)
    engines = {"v1.0": contract_defaults(), "v1.1": load_recommended()}
    keys = [(st, f, n) for st in SETS for f in FARMERS for n in engines]
    with ProcessPoolExecutor(a.workers) as pool:
        done = run_counts(pool, [(Variant(engines[n]), st, f, (HOLDOUT,), a.repeats) for st, f, n in keys])
    rows = []
    for (st, f, n), c in zip(keys, done):
        old = c5_row(engines[n], st, f) if a.repeats == 20 else None
        rows.append({"set": st, "farmer": f, "engine": n, **c,
                     "same_as_c5_sweep": None if old is None else old == c})
    out = {"engine_version": ENGINE_VERSION, "split_seed": SPLIT_SEED, "farmer_seed": SEED,
           "repeats": a.repeats, "half": HOLDOUT,
           "thresholds": {n: asdict(t) for n, t in engines.items()}, "rows": rows}
    (OUT / "v1_1_results.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    print(table(rows))
    print("same as c5_sweep.csv:", [r["same_as_c5_sweep"] for r in rows])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
