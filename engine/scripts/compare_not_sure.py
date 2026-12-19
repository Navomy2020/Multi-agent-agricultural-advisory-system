"""Day 9: what changes when not_sure is left out of the information gain?

Three rules for the EIG of a question with n options (not_sure included):
    new      : real options only (engine/question_select.py today)
    old      : not_sure counted with 1/n         -> (1 - 1/n) * new
    db_naive : not_sure read from the database as p = 0.5 and counted as an option
               -> max(0, new - 0.5 * H(belief))
The belief update is the same in all three.  Same seeds, so the runs are paired.

Read-only, prints Markdown.  Usage (from the repo root):
    python -m engine.scripts.compare_not_sure [--repeats 20] [--symptom-repeats 5]
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

from engine_interface import CnnOutput, EngineConfig

import engine.engine as engine_module
from engine.context import STAGES
from engine.engine import KrishimitraEngine
from engine.knowledge import InMemoryKnowledgeRepo
from engine.question_select import (
    EIG_TIE_TOL,
    _entropy_bits,
    _log_posterior,
    allowed_at,
    expected_information_gain,
    next_question,
)
from engine.sim.farmer import make_farmer
from engine.sim.harness import assign_stages, context_for, load_rows, run
from engine.sim.metrics import _pct, summarise
from engine.sim.run import ROOT

CFG = EngineConfig()


def rule(name: str):
    if name == "new":
        return next_question

    def choose(state, repo, cfg, stage=None):
        left = sorted(q for q in set(repo.questions()) - set(state.asked) if allowed_at(repo, q, stage))
        if not left:
            return None
        h = _entropy_bits(_log_posterior(state.posterior, cfg.eig_top_k)[1])
        eig = {}
        for q in left:
            new = expected_information_gain(state.posterior, q, repo, cfg.eig_top_k)
            old = (1 - 1 / len(repo.options(q))) * new
            eig[q] = old if name == "old" else max(0.0, new - 0.5 * h)
        best = max(eig.values())
        q = next(q for q in left if eig[q] >= best - EIG_TIE_TOL)
        return q, eig[q]

    return choose


def load():
    repo = InMemoryKnowledgeRepo(ROOT / "knowledge" / "likelihoods.csv")
    return repo, assign_stages(load_rows(ROOT / "training" / "preds_test.csv", sorted(repo.diseases())), 42)


def job(args):
    name, farmer, symptom_only, repeats = args
    engine_module.next_question = rule(name)
    repo, rows = load()
    return run(rows, repo, CFG, make_farmer(farmer), repeats, 42, symptom_only)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repeats", type=int, default=20)
    ap.add_argument("--symptom-repeats", type=int, default=5)
    ap.add_argument("--workers", type=int, default=3)
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    repo, rows = load()

    eng, starts = KrishimitraEngine(), []
    for r in rows:
        step = eng.start(CnnOutput(dict(r.probs), ood=False), context_for(r.stage), repo, CFG)
        if max(step.state.posterior.values()) < CFG.confirm_threshold:
            starts.append((r.image_id, r.stage, step.state))
    for s in STAGES:
        starts.append((f"symptom-only, {s}", s, eng.start_symptom_only(context_for(s), repo, CFG).state))
    print("| rule | starts | first question differs from new | would stop (gain < 0.02) |\n|---|---|---|---|")
    moves = Counter()
    for name in ("old", "db_naive"):
        changed = stopped = 0
        for label, stage, state in starts:
            blank = type(state)(state.posterior, (), (), state.mode, state.engine_version)
            new, other = (rule(n)(blank, repo, CFG, stage) for n in ("new", name))
            changed += new[0] != other[0]
            stopped += other[1] < CFG.min_info_gain_bits
            if name == "old" and new[0] != other[0]:
                moves[other[0], new[0]] += 1
                if label.startswith("symptom"):
                    print(f"<!-- {label}: old {other[0]}, new {new[0]} -->")
        print(f"| {name} | {len(starts)} | {changed} | {stopped} |")
    print("\nFirst question, old -> new: " + ", ".join(f"{o} -> {n} ({c})" for (o, n), c in moves.most_common()) + "\n")

    jobs = [(n, f, s, a.symptom_repeats if s else a.repeats) for s in (True, False)
            for f in ("honest", "unsure", "mistaken") for n in ("new", "old")]
    with ProcessPoolExecutor(a.workers) as pool:
        done = dict(zip(((n, f, s) for n, f, s, _ in jobs), pool.map(job, jobs)))
    print("| path | farmer | runs that ask | different questions | top-1 old -> new | escalated old -> new "
          "| confirmed correct old -> new | avg questions old -> new |\n|---|---|---|---|---|---|---|---|")
    for s in (False, True):
        for f in ("honest", "unsure", "mistaken"):
            pairs = [(x, y) for x, y in zip(done["old", f, s], done["new", f, s])
                     if x.questions_asked or y.questions_asked]
            o, n = (summarise([p[i] for p in pairs]) for i in (0, 1))
            diff = sum(x.question_ids != y.question_ids for x, y in pairs)
            print(f"| {'symptom-only' if s else 'photo'} | {f} | {len(pairs)} | {diff} ({100 * diff / len(pairs):.0f}%) "
                  f"| {_pct(o.final_acc)} -> {_pct(n.final_acc)} | {_pct(o.escalation_rate)} -> {_pct(n.escalation_rate)} "
                  f"| {_pct(o.confirmed_acc)} -> {_pct(n.confirmed_acc)} | {o.avg_questions:.2f} -> {n.avg_questions:.2f} |")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
