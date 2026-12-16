"""Day 6: first question chosen by expected information gain for 10 real test images.

Read-only, prints a Markdown report.  Images: the first two misclassified test images
of each top confused pair, in file order.  The probabilities in preds_test.csv already
include the temperature, so it is not applied here.

Usage (from the repo root):
    py -3.11 engine/scripts/check_c3.py [--likelihoods knowledge/likelihoods.csv]
"""

from __future__ import annotations

import argparse
import math
import sys
from collections import Counter
from itertools import combinations
from pathlib import Path

from eval_c2 import ROOT  # same directory; also sets sys.path
from review_b4 import TOP_PAIRS, bayes, kind, read, seed_rule, table, top

from engine_interface import EngineConfig, EngineState

from engine.knowledge import NOT_SURE, InMemoryKnowledgeRepo, load_levels
from engine.posterior import ImageStart, initial_posterior
from engine.question_select import expected_information_gain, next_question

IMAGES_PER_PAIR = 2
# The message text of these asks about heads or grains (GAPS.md G45 names the first two).
NEED_HEADS = ("q_head_look", "q_grain_look", "q_husk_colour", "q_grain_head")


class SeedRepo:
    """The same table normalised as app/knowledge/seed.py does (not_sure included)."""

    def __init__(self, repo: InMemoryKnowledgeRepo, p: dict[tuple, float]) -> None:
        self.questions, self.options, self._p = repo.questions, repo.options, p

    def likelihood(self, d: str, q: str, o: str) -> float:
        return self._p[d, q, o]


def not_sure_bits(p: dict[str, float], q: str, repo) -> float:
    """Share of the EIG that comes from not_sure: P(not_sure) * KL(post | not_sure || post).
    Summed over all options this is the EIG."""
    like = {d: repo.likelihood(d, q, NOT_SURE) for d in p}
    after = bayes(p, like)
    return math.fsum(p[d] * like[d] for d in p) * math.fsum(
        after[d] * math.log2(after[d] / p[d]) for d in p)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--likelihoods", type=Path, default=ROOT / "knowledge" / "likelihoods.csv")
    ap.add_argument("--preds", type=Path, default=ROOT / "training" / "preds_test.csv")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    cfg = EngineConfig()
    repo = InMemoryKnowledgeRepo(a.likelihoods)
    ids = sorted(repo.diseases())
    rows = read(a.likelihoods)
    levels = load_levels(a.likelihoods)
    kinds = {(r["disease_id"], r["question_id"], r["option_id"]): kind(r["evidence_note"]) for r in rows}
    real = {q: [o for o in repo.options(q) if o != NOT_SURE] for q in repo.questions()}
    separates = {q["id"]: q["separates"].split(";") for q in read(ROOT / "knowledge" / "questions.csv")}
    seed_repo = SeedRepo(repo, seed_rule(rows, read(ROOT / "knowledge" / "question_options.csv")))
    print(f"Rows: {len(rows)}. Evidence: {dict(Counter(kinds.values()))}.\n")

    pi = repo.context_prior("vegetative", "virippu", None)  # flat for every stage and season today
    preds = read(a.preds)
    images = []
    for pair in TOP_PAIRS:
        wrong = [r for r in preds if {r["label"], r["pred"]} == set(pair)]
        for r in wrong[:IMAGES_PER_PAIR]:
            raw = {d: float(r[f"p_{d}"]) for d in ids}
            total = math.fsum(raw.values())
            start = initial_posterior({d: v / total for d, v in raw.items()}, None, cfg, pi_ctx=pi)
            assert isinstance(start, ImageStart), f"{r['image_id']} would be OOD"
            images.append((r["image_id"], r["label"], r["pred"], start.posterior))

    def best_pair(p: dict[str, float], q: str) -> tuple[float, str, str]:
        """Largest (post(x) + post(y)) * EIG of q between x and y alone."""
        def score(x: str, y: str) -> float:
            mass = p[x] + p[y]
            return mass * expected_information_gain({x: p[x] / mass, y: p[y] / mass}, q, repo)
        return min((-score(x, y), x, y) for x, y in combinations(ids, 2))

    def deciding_option(x: str, y: str, q: str) -> str:
        """Where the likelihoods of x and y differ most (largest ratio, then more source rows)."""
        return min(real[q], key=lambda o: (
            -round(abs(math.log(repo.likelihood(x, q, o) / repo.likelihood(y, q, o))), 9),
            (kinds[x, q, o] != "SOURCE") + (kinds[y, q, o] != "SOURCE"), o))

    main_rows, evidence, ranking, seed_rows = [], [], [], []
    for img, label, pred, p in images:
        state = EngineState(posterior=p, asked=(), answers=(), mode="image", engine_version="c3-check")
        q, eig = next_question(state, repo, cfg)
        _, x, y = best_pair(p, q)
        o = deciding_option(x, y, q)
        asked = "would not be asked" if max(p.values()) >= cfg.confirm_threshold else "yes"
        main_rows.append([img, label, top(p), q, f"{eig:.4f}", f"{x} / {y}", asked])

        kx, ky = kinds[x, q, o], kinds[y, q, o]
        n = {d: sum(kinds[d, q, w] == "SOURCE" for w in real[q]) for d in (x, y)}
        flags = []
        if (kx, ky) != ("SOURCE", "SOURCE"):
            flags.append("non-source")
        if q in NEED_HEADS:
            flags.append("needs heads")
        if not {x, y} <= set(separates[q]):
            flags.append("outside `separates`")
        if not {label, pred} <= {x, y}:
            flags.append("not the confused pair")
        evidence.append([img, q, o, f"{x}: {levels[x, q][o]} ({kx})", f"{y}: {levels[y, q][o]} ({ky})",
                         f"{n[x]} and {n[y]} of {len(real[q])}", ", ".join(flags) or "-"])

        order = sorted(((expected_information_gain(p, k, repo), k) for k in real), key=lambda t: (-t[0], t[1]))
        ranking.append([img, *(f"{k} {v:.4f}" for v, k in order[:4])])

        sq, seig = next_question(state, seed_repo, cfg)
        worst = max((not_sure_bits(p, k, seed_repo), k) for k in real)
        seed_rows.append([img, q, f"{max(abs(not_sure_bits(p, k, repo)) for k in real):.1e}",
                          sq + (" (changed)" if sq != q else ""), f"{seig:.4f}",
                          f"{not_sure_bits(p, sq, seed_repo):.4f}", f"{worst[0]:.4f} ({worst[1]})"])

    print("## Table\n")
    table(["image", "true class", "starting top-3", "first question", "EIG (bits)",
           "best separates", "asked?"], main_rows)
    print("## Evidence behind the two classes\n")
    table(["image", "question", "option", "class 1", "class 2", "SOURCE options", "flags"], evidence)
    print("Flags:", dict(Counter(f for r in evidence for f in r[-1].split(", "))), "\n")
    print("## Runners-up\n")
    table(["image", "1", "2", "3", "4"], ranking)
    print("## not_sure\n")
    table(["image", "engine rule: first question", "not_sure bits, largest of all questions",
           "seed.py rule: first question", "EIG", "of which not_sure",
           "largest not_sure bits"], seed_rows)

    chosen = list(dict.fromkeys(r[3] for r in main_rows))
    print("## Levels of the chosen questions\n")
    for q in chosen:
        print(f"{q} (`separates`: {', '.join(separates[q])})\n")
        table(["class", *real[q]],
              [[d, *(f"{levels[d, q][o]} ({kinds[d, q, o]}) {repo.likelihood(d, q, o):.3f}" for o in real[q])]
               for d in ids])
    return 0


if __name__ == "__main__":
    sys.exit(main())
