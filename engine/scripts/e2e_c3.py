"""Day 7: end-to-end check of the real engine on 5 test images with hand-picked answers.

Images: the first misclassified test image of each top confused pair (the same
choice as review_b4.py).  Each answer is the TRUE disease's ``always`` option for
the question asked, else its ``often`` option (if several, the one with the
higher probability, then the first in the CSV).  If the true disease has neither,
the answer is ``not_sure`` and the step is flagged.

Every step is printed: belief top-3 -> question -> answer -> new top-3 -> decision.
A run is FLAGGED if the true disease's probability at the end is not higher than
at the start; a single answer that lowers it is also shown.

The probabilities in preds_test.csv already include the temperature; it is not
applied here.  ``ood=False``: A's gate verdict is not in the CSV.  The context is
fixed (vegetative, virippu); the context prior is flat today, so it has no effect.

Usage (from the repo root):
    python engine/scripts/e2e_c3.py [--likelihoods knowledge/likelihoods.csv]
"""

from __future__ import annotations

import argparse
import math
import sys
from datetime import date
from pathlib import Path

from eval_c2 import ROOT  # same directory; also sets sys.path
from review_b4 import TOP_PAIRS, read, top

from engine_interface import Ask, CnnOutput, Confirm, Context, EngineConfig

from engine.engine import KrishimitraEngine
from engine.knowledge import NOT_SURE, InMemoryKnowledgeRepo, load_levels

CTX = Context(date(2026, 6, 1), "virippu", None, date(2026, 7, 10))  # 39 days: vegetative
PREFERRED = ("always", "often")


def hand_answer(levels, repo, disease: str, q: str) -> tuple[str, str]:
    """(option, level word) the true disease shows most; not_sure if no always/often."""
    row = levels.get((disease, q), {})
    for word in PREFERRED:
        opts = [o for o in repo.options(q) if o != NOT_SURE and row.get(o) == word]
        if opts:
            return max(opts, key=lambda o: repo.likelihood(disease, q, o)), word
    return NOT_SURE, "none: no always/often option"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--likelihoods", type=Path, default=ROOT / "knowledge" / "likelihoods.csv")
    ap.add_argument("--preds", type=Path, default=ROOT / "training" / "preds_test.csv")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    repo = InMemoryKnowledgeRepo(a.likelihoods)
    levels = load_levels(a.likelihoods)
    ids = sorted(repo.diseases())
    cfg = EngineConfig()
    eng = KrishimitraEngine()
    preds = read(a.preds)
    print(f"Engine {eng.engine_version}; {cfg}; not_sure counts: {eng.not_sure_counts_as_question}\n")

    flagged = []
    for pair in TOP_PAIRS:
        r = next(r for r in preds if {r["label"], r["pred"]} == set(pair))
        true = r["label"]
        raw = {d: float(r[f"p_{d}"]) for d in ids}
        total = math.fsum(raw.values())
        step = eng.start(CnnOutput({d: v / total for d, v in raw.items()}, False), CTX, repo, cfg)
        p_start = step.state.posterior[true]
        print(f"### {r['image_id']}: true {true}, CNN top-1 {r['pred']} ({float(r['confidence']):.3f})\n")
        print(f"Start belief: {top(step.state.posterior)}  (true {true}: {p_start:.3f})\n")
        n = 0
        notes = []
        while isinstance(step, Ask):
            n += 1
            q = step.question_id
            before = step.state.posterior
            opt, word = hand_answer(levels, repo, true, q)
            step = eng.answer(step.state, q, opt, repo, cfg)
            after = step.state.posterior
            move = after[true] - before[true]
            mark = "" if move > 0 else "  <-- true disease did not rise"
            print(f"{n}. belief: {top(before)}\n   question: {q}\n   answer: {opt} ({true}: {word})\n"
                  f"   new belief: {top(after)}  (true {true}: {before[true]:.3f} -> {after[true]:.3f}){mark}")
            if move <= 0:
                notes.append(f"{q} = {opt}: {before[true]:.3f} -> {after[true]:.3f}")
        if isinstance(step, Confirm):
            ok = "correct" if step.disease_id == true else "WRONG"
            decision = f"Confirm {step.disease_id} ({step.posterior:.3f}), {ok}"
        else:
            decision = f"Escalate ({step.reason})"
        p_end = step.state.posterior[true]
        print(f"\nDecision after {n} question(s): {decision}. True {true}: {p_start:.3f} -> {p_end:.3f}")
        if p_end <= p_start:
            flagged.append(r["image_id"])
            print(f"**FLAG: the true disease did not rise ({p_start:.3f} -> {p_end:.3f}).**")
        for note in notes:
            print(f"- step did not raise the true disease: {note}")
        print()
    print(f"Flagged runs: {flagged or 'none'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
