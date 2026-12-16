"""Day 5: review member B's draft likelihoods.csv (B4).  Prints a Markdown report.

Read-only: nothing is written, and no engine rule is changed.  The probabilities
in preds_test.csv already include the temperature, so it is not applied here.

Usage (from the repo root):
    git show feat/knowledge-b4-likelihoods:knowledge/likelihoods.csv > <scratch>/b4.csv
    python engine/scripts/review_b4.py --likelihoods <scratch>/b4.csv
"""

from __future__ import annotations

import argparse
import csv
import importlib.util
import math
import sys
from collections import Counter
from itertools import combinations
from pathlib import Path

from eval_c2 import ROOT  # same directory; also sets sys.path

from engine.context import load_disease_ids
from engine.knowledge import COLUMNS, LEVEL_WEIGHTS, NOT_SURE, InMemoryKnowledgeRepo, load_levels
from engine.posterior import ImageStart, initial_posterior

STEP = {"rarely": 0, "sometimes": 1, "often": 2, "always": 3}
MIN_STEPS = 2
# engine/NOTES.md, Day 4, in that order.
TOP_PAIRS = [
    ("tungro", "blast"),
    ("downy_mildew", "brown_spot"),
    ("bacterial_panicle_blight", "normal"),
    ("downy_mildew", "blast"),
    ("normal", "tungro"),
]
PREFIX = "KAU-POP only; IRRI Section 2 Ch.2 pending: "  # B's leaf blight / streak rows
NOT_EVIDENCE = ("NOT DESCRIBED", "RULE", "JUDGMENT")

Posterior = dict[str, float]


def read(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def kind(note: str) -> str:
    """SOURCE, or the marker that B put at the start of the evidence note."""
    note = note.removeprefix(PREFIX)
    return next((k for k in NOT_EVIDENCE if note.startswith(k)), "SOURCE")


def bayes(p: Posterior, like: dict[str, float]) -> Posterior:
    raw = {d: p[d] * like[d] for d in p}
    total = math.fsum(raw.values())
    return {d: v / total for d, v in raw.items()}


def top(p: Posterior, n: int = 3) -> str:
    best = sorted(p, key=lambda d: (-p[d], d))[:n]
    return ", ".join(f"{d} {p[d]:.3f}" for d in best)


def table(head: list[str], rows: list[list[str]]) -> None:
    print("| " + " | ".join(head) + " |\n|" + "---|" * len(head))
    for r in rows:
        print("| " + " | ".join(r) + " |")
    print()


def find_errors(rows: list[dict[str, str]], known: dict[str, list[str]], ids: list[str]) -> list[str]:
    """Every problem at once (load_levels stops at the first one)."""
    errors, seen = [], Counter()
    for line, r in enumerate(rows, 2):
        d, q, o = r["disease_id"], r["question_id"], r["option_id"]
        seen[d, q, o] += 1
        if d not in ids:
            errors.append(f"line {line}: unknown disease {d!r}")
        if q not in known:
            errors.append(f"line {line}: unknown question {q!r}")
        elif o not in known[q]:
            errors.append(f"line {line}: unknown option {o!r} of {q}")
        if r["level"] not in LEVEL_WEIGHTS:
            errors.append(f"line {line}: bad level {r['level']!r}")
        if not r["pop_ref"] or not r["evidence_note"]:
            errors.append(f"line {line}: empty pop_ref or evidence_note")
    errors += [f"duplicate row {k}" for k, n in seen.items() if n > 1]
    errors += [f"missing row {(d, q, o)}" for d in ids for q in known for o in known[q]
               if not seen[d, q, o]]
    return errors


def seed_rule(rows: list[dict[str, str]], options: list[dict[str, str]]) -> dict[tuple, float]:
    """P(option | d, q) exactly as app/knowledge/seed.py computes it (not_sure included)."""
    spec = importlib.util.spec_from_file_location("seed", ROOT / "app" / "knowledge" / "seed.py")
    seed = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(seed)
    copy = [dict(r) for r in rows]
    seed.add_probabilities(copy, options)
    return {(r["disease_id"], r["question_id"], r["option_id"]): float(r["p"]) for r in copy}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--likelihoods", required=True, type=Path)
    ap.add_argument("--preds", type=Path, default=ROOT / "training" / "preds_test.csv")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    ids = sorted(load_disease_ids())
    rows = read(a.likelihoods)
    option_rows = read(ROOT / "knowledge" / "question_options.csv")
    known: dict[str, list[str]] = {q["id"]: [] for q in read(ROOT / "knowledge" / "questions.csv")}
    for o in option_rows:
        known[o["question_id"]].append(o["option_id"])

    # --- 2, 3: loading and completeness -----------------------------------
    print("## 1. Loading and completeness\n")
    if list(rows[0]) != COLUMNS:
        raise SystemExit(f"columns {list(rows[0])} != {COLUMNS}")
    errors = find_errors(rows, known, ids)
    print(f"Rows: {len(rows)}. Errors: {len(errors)}.")
    for e in errors:
        print(f"- {e}")
    if errors:
        return 1
    repo = InMemoryKnowledgeRepo(a.likelihoods)
    levels = load_levels(a.likelihoods)
    real = {q: [o for o in repo.options(q) if o != NOT_SURE] for q in repo.questions()}
    sums = [math.fsum(repo.likelihood(d, q, o) for o in repo.options(q)) for d in ids for q in real]
    want = len(ids) * sum(map(len, known.values()))
    print(f"Expected {len(ids)} classes x {len(known)} questions x options = {want} rows. "
          f"(class, question) pairs: {len(sums)}, largest |sum - 1| = {max(abs(s - 1) for s in sums):.1e}.")
    kinds = {(r["disease_id"], r["question_id"], r["option_id"]): kind(r["evidence_note"]) for r in rows}
    print("Evidence of all rows:", dict(Counter(kinds.values())),
          f"; reviewed_by filled: {sum(bool(r['reviewed_by']) for r in rows)}.")
    print("SOURCE rows by level:", dict(Counter(levels[d, q][o] for (d, q, o), k in kinds.items() if k == "SOURCE")))
    print("(question, option) cells where 2 or more classes have a SOURCE row:",
          sum(sum(kinds[d, q, o] == "SOURCE" for d in ids) >= 2 for q in real for o in real[q]),
          "of", sum(map(len, real.values())))
    print("SOURCE rows per class:",
          ", ".join(f"{d} {sum(kinds[k] == 'SOURCE' for k in kinds if k[0] == d)}" for d in ids), "\n")

    empty = [(d, q) for d in ids for q in real
             if all(levels[d, q][o] == "rarely" for o in real[q])]  # G41

    # --- images ------------------------------------------------------------
    pi = repo.context_prior("vegetative", "virippu", None)  # flat for every stage and season today
    preds = read(a.preds)
    images = []
    for pair in TOP_PAIRS:
        r = next(r for r in preds if {r["label"], r["pred"]} == set(pair))
        raw = {d: float(r[f"p_{d}"]) for d in ids}
        total = math.fsum(raw.values())
        start = initial_posterior({d: v / total for d, v in raw.items()}, None, pi_ctx=pi)
        assert isinstance(start, ImageStart), f"{r['image_id']} would be OOD"
        images.append((r["image_id"], r["label"], r["pred"], pair, start.posterior))

    def like(q: str, o: str) -> dict[str, float]:
        return {d: repo.likelihood(d, q, o) for d in ids}

    # --- 4: not_sure ---------------------------------------------------------
    print("## 2. not_sure\n")
    seed_p = seed_rule(rows, option_rows)
    out = []
    for q in real:
        s = {d: seed_p[d, q, NOT_SURE] for d in ids}
        e = like(q, NOT_SURE)
        lo, hi = min(s.values()), max(s.values())
        shift = {"e": (0.0, "", ""), "s": (0.0, "", "")}
        for img, *_, p0 in images:
            for key, lk in (("e", e), ("s", s)):
                p1 = bayes(p0, lk)
                shift[key] = max(shift[key], *((abs(p1[d] - p0[d]), img, d) for d in ids))
        most = [d for d in ids if s[d] == hi]
        out.append([q, f"{min(e.values()):.4f} to {max(e.values()):.4f}", f"{shift['e'][0]:.1e}",
                    f"{lo:.3f} to {hi:.3f}", f"{hi / lo:.2f}x", ", ".join(most),
                    f"{shift['s'][0]:.3f} ({shift['s'][2]}, {shift['s'][1]})"])
    table(["question", "(a) P(not_sure)", "(a) largest change", "(b) P(not_sure)", "(b) max / min",
           "(b) classes it favours", "(b) largest change"], out)
    print("Rule (b), all 8 questions answered not_sure, one after the other:\n")
    out = []
    for img, label, _, _, p0 in images:
        pa, pb = p0, p0
        for q in real:
            pa = bayes(pa, like(q, NOT_SURE))
            pb = bayes(pb, {d: seed_p[d, q, NOT_SURE] for d in ids})
        out.append([img, label, top(p0), top(pa), top(pb)])
    table(["image", "true", "start", "(a) after 8 x not_sure", "(b) after 8 x not_sure"], out)

    # --- 5, 6: separation ----------------------------------------------------
    def gaps(x: str, y: str, allowed: tuple[str, ...] | None) -> list[tuple]:
        """Options of every question, biggest level difference first.  Ties: no
        all-rarely class there, then more source rows, then the likelihood ratio, then the name."""
        found = []
        for q in real:
            for o in real[q]:
                if allowed and not (kinds[x, q, o] in allowed and kinds[y, q, o] in allowed):
                    continue
                steps = abs(STEP[levels[x, q][o]] - STEP[levels[y, q][o]])
                g41 = (x, q) in empty or (y, q) in empty
                ratio = abs(math.log(repo.likelihood(x, q, o) / repo.likelihood(y, q, o)))
                guessed = (kinds[x, q, o] != "SOURCE") + (kinds[y, q, o] != "SOURCE")
                found.append((-steps, g41, guessed, -ratio, q, o))
        return sorted(found)

    def top_source_option(d: str, q: str) -> set[str]:
        """Options that a source row calls often or always."""
        return {o for o in real[q] if kinds[d, q, o] == "SOURCE" and STEP[levels[d, q][o]] >= 2}

    def both_described(x: str, y: str) -> list[str]:
        """Questions where the sources give each class its own, different typical answer."""
        return [q for q in real if top_source_option(x, q) and top_source_option(y, q)
                and not top_source_option(x, q) & top_source_option(y, q)]

    def cell(d: str, q: str, o: str) -> str:
        return f"{levels[d, q][o]} ({kinds[d, q, o]})"

    print("## 3. Separation, top 5 confused pairs\n")
    strict_only = ("SOURCE",)
    out_l, out_s = [], []
    for x, y in TOP_PAIRS:
        s, _, _, _, q, o = gaps(x, y, None)[0]
        out_l.append([f"{x} / {y}", q, o, cell(x, q, o), cell(y, q, o),
                      "yes" if -s >= MIN_STEPS else "no"])
        g = gaps(x, y, strict_only)
        if g:
            s, _, _, _, q, o = g[0]
            out_s.append([f"{x} / {y}", q, o, levels[x, q][o], levels[y, q][o],
                          "yes" if -s >= MIN_STEPS else "no", ", ".join(both_described(x, y)) or "none"])
        else:
            out_s.append([f"{x} / {y}", "none", "-", "-", "-", "no", ", ".join(both_described(x, y)) or "none"])
    print("Strict (source rows on both sides):\n")
    table(["pair (A / B)", "best question", "option", "level A", "level B", "separates?",
           "both described, different answers"], out_s)
    print("Loose (any row):\n")
    table(["pair (A / B)", "best question", "option", "level A", "level B", "separates?"], out_l)

    print("## 4. All pairs\n")
    pairs = list(combinations(ids, 2))
    for name, allowed in (("strict", strict_only), ("strict, JUDGMENT rows also allowed", ("SOURCE", "JUDGMENT")),
                          ("loose", None)):
        ok = [(x, y, g[0]) for x, y in pairs if (g := gaps(x, y, allowed)) and -g[0][0] >= MIN_STEPS]
        print(f"- {name}: {len(ok)} of {len(pairs)} pairs separated, {len(pairs) - len(ok)} missing.")
        if len(ok) <= 10:
            for x, y, (s, _, _, _, q, o) in ok:
                print(f"  - {x} / {y}: {q} {o}, {levels[x, q][o]} vs {levels[y, q][o]}")
    weak = [f"{x} / {y}" for x, y in pairs if all(g[1] for g in gaps(x, y, None) if -g[0] >= MIN_STEPS)]
    print(f"- loose, but only through an all-rarely (G41) question: {', '.join(weak) or 'none'}")
    described = [(x, y, both_described(x, y)) for x, y in pairs]
    print(f"- both described with different typical answers: {sum(bool(q) for *_, q in described)} pairs")
    for x, y, qs in described:
        if qs:
            print(f"  - {x} / {y}: {', '.join(qs)}")
    print()

    # --- 7: preview ------------------------------------------------------------
    print("## 5. Preview (engine rule, P_train correction on, flat context)\n")

    def typical(d: str, q: str) -> str | None:
        """The single most likely real option, or None on a tie."""
        best = max(STEP[levels[d, q][o]] for o in real[q])
        hit = [o for o in real[q] if STEP[levels[d, q][o]] == best]
        return hit[0] if len(hit) == 1 else None

    out = []
    for img, label, pred, pair, p0 in images:
        # Questions that separate the pair (loose) and have one typical answer for each class.
        ask = list(dict.fromkeys(
            q for s, _, _, _, q, _ in gaps(*pair, None)
            if -s >= MIN_STEPS and typical(label, q) and typical(pred, q)
            and typical(label, q) != typical(pred, q)))
        q = ask[0]
        good, bad = typical(label, q), typical(pred, q)
        out.append([img, label, "start", "-", top(p0), f"{p0[label]:.3f}"])
        for name, o in (("true answer", good), ("wrong answer", bad), ("not_sure", NOT_SURE)):
            p = bayes(p0, like(q, o))
            out.append(["", "", name, f"{q} = {o}", top(p), f"{p[label]:.3f}"])
        p = bayes(p0, like(q, bad))
        for i, q2 in enumerate(ask[1:3], 1):
            p = bayes(p, like(q2, typical(label, q2)))
            out.append(["", "", f"wrong, then {i} true", f"{q2} = {typical(label, q2)}", top(p), f"{p[label]:.3f}"])
    table(["image", "true class", "case", "answer", "top-3", "P(true class)"], out)

    # --- 8: G41 ------------------------------------------------------------------
    print(f"## 6. G41: {len(empty)} all-rarely (class, question) pairs\n")
    print("`no evidence` = the class keeps its start probability, whatever the answer.\n")

    def no_evidence(p: Posterior, q: str, o: str) -> Posterior:
        """One update where the all-rarely classes get the average likelihood of the others."""
        lk = like(q, o)
        rest = [d for d in ids if (d, q) not in empty]
        mean = math.fsum(p[d] * lk[d] for d in rest) / math.fsum(p[d] for d in rest)
        return bayes(p, {d: lk[d] if d in rest else mean for d in ids})

    out = []
    for d, q in empty:
        own = repo.likelihood(d, q, real[q][0])
        shifts, factors = [], []
        for img, *_, p0 in images:
            for o in real[q]:
                p1, ref = bayes(p0, like(q, o)), no_evidence(p0, q, o)
                shifts.append((p1[d] - ref[d], img, o, ref[d], p1[d]))
                factors.append((p1[d] / (1 - p1[d])) / (ref[d] / (1 - ref[d])))
        up, down = max(shifts), min(shifts)
        out.append([d, q, f"{own:.3f}", f"{min(factors):.2f}x to {max(factors):.2f}x",
                    f"{up[0]:+.3f} ({up[3]:.3f} -> {up[4]:.3f}, {up[1]}, {up[2]})",
                    f"{down[0]:+.3f} ({down[3]:.3f} -> {down[4]:.3f}, {down[1]}, {down[2]})"])
    table(["class", "question", "P per option", "change in odds", "largest rise", "largest fall"], out)
    affected = list(dict.fromkeys(q for _, q in empty))
    out, flips, n = [], 0, 0
    for img, label, _, _, p0 in images:
        for q in affected:
            for o in real[q]:
                p1, ref = bayes(p0, like(q, o)), no_evidence(p0, q, o)
                t1, t2 = max(p1, key=p1.get), max(ref, key=ref.get)
                n += 1
                if t1 != t2:
                    flips += 1
                    out.append([img, label, f"{q} = {o}", top(p1, 2), top(ref, 2)])
    print(f"Top-1 differs between B's levels and `no evidence` in {flips} of {n} "
          "(image, question, option) cases:\n")
    table(["image", "true class", "answer", "with B's levels", "no evidence"], out)

    print("Checks of the numbers in GAPS.md G41:\n")
    for q, o, names in (("q_grain_head", "upright", ["tungro", "dead_heart", "downy_mildew", "normal", "blast", "bacterial_panicle_blight"]),
                        ("q_spot_centre", "dark_uniform", ["normal", "blast"]),
                        ("q_lesion_shape", "oval", ["normal", "blast"])):
        print(f"- {q} = {o}: " + ", ".join(f"{d} {repo.likelihood(d, q, o):.4f}" for d in names))
    print("- seed.py, q_grain_head = not_sure: " + ", ".join(f"{d} {seed_p[d, 'q_grain_head', NOT_SURE]:.4f}" for d in ids))
    return 0


if __name__ == "__main__":
    sys.exit(main())
