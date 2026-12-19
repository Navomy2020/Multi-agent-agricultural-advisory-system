"""C4 Day 9: the full simulation.  Every test image, 3 farmers, with and without the CNN.

Usage (from the repo root):
    python -m engine.sim.full_run [--repeats 20] [--seed 42] [--workers 4]

Writes one row per case to engine/reports/full_<path>_<farmer>_<date>.csv, where path is
``image`` or ``symptom``, and prints the Markdown tables of engine/NOTES.md "C4 - Day 9".

The six jobs run in separate processes.  Every case has its own seeded generator, so
the number of workers does not change the results.  T is never applied here.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter, defaultdict
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from engine_interface import EngineConfig

import engine  # noqa: F401  (puts docs/contracts on sys.path)
from engine.context import STAGES
from engine.knowledge import InMemoryKnowledgeRepo
from engine.sim.farmer import make_farmer
from engine.sim.harness import CaseResult, assign_stages, load_rows, run
from engine.sim.metrics import TOP_PAIRS, _pct, by_class, summarise
from engine.sim.run import ROOT, write_csv

FARMERS = ("honest", "unsure", "mistaken")
TARGET = 0.10  # questions should add at least this much top-1 on a hard pair
BROAD = ("q_lesion_location", "q_insects_seen", "q_spots_or_yellowing")


@dataclass(frozen=True)
class QuestionStats:
    asked: int
    images: int
    mean_gain: float | None  # bits, when chosen
    before: float | None  # top-1 accuracy just before the answer
    after: float | None  # ... and just after it
    final_asked: float | None  # final top-1 of the cases that got this question
    final_not_asked: float | None  # ... of the cases that got OTHER questions only


def mean(xs: Sequence[float]) -> float | None:
    return sum(xs) / len(xs) if xs else None


def question_stats(results: Sequence[CaseResult], questions: Sequence[str]) -> dict[str, QuestionStats]:
    gains, before, after = defaultdict(list), defaultdict(list), defaultdict(list)
    final, images = defaultdict(list), defaultdict(set)
    questioned = [r for r in results if r.questions_asked]
    for r in questioned:
        path = r.top1_path.split(";")
        for i, (q, g) in enumerate(zip(r.question_ids.split(";"), r.info_gains.split(";"))):
            gains[q].append(float(g))
            before[q].append(path[i] == r.true_class)
            after[q].append(path[i + 1] == r.true_class)
            final[q].append(r.final_disease == r.true_class)
            images[q].add(r.image_id)
    right, n = sum(r.final_disease == r.true_class for r in questioned), len(questioned)
    return {
        q: QuestionStats(
            len(gains[q]), len(images[q]), mean(gains[q]), mean(before[q]), mean(after[q]),
            mean(final[q]),
            (right - sum(final[q])) / (n - len(final[q])) if n > len(final[q]) else None,
        )
        for q in questions
    }


def in_pair(results: Sequence[CaseResult], pair: tuple[str, str]) -> list[CaseResult]:
    """True class and CNN top-1 both in the pair."""
    return [r for r in results if {r.true_class, r.cnn_top1} <= set(pair)]


def start_acc(results: Sequence[CaseResult]) -> float | None:
    return mean([r.top1_path.split(";")[0] == r.true_class for r in results])


def target_met(results: Sequence[CaseResult]) -> bool:
    s = summarise(results)
    return s.final_acc - s.cnn_acc >= TARGET - 1e-9


def _pts(a: float | None, b: float | None) -> str:
    return "-" if a is None or b is None else f"{100 * (b - a):+.1f}"


def _table(head: list[str], rows: list[list[str]]) -> None:
    print("| " + " | ".join(head) + " |")
    print("|" + "---|" * len(head))
    for r in rows:
        print("| " + " | ".join(r) + " |")
    print()


def report_image(by_farmer: dict[str, list[CaseResult]], questions: Sequence[str]) -> None:
    print("### With photo: overall\n")
    rows = []
    for f, res in by_farmer.items():
        asked = [r for r in res if r.questions_asked]
        for name, part in (("all", res), ("questioned only", asked)):
            s = summarise(part)
            rows.append([f, name, str(len({r.image_id for r in part})), str(s.n), _pct(s.cnn_acc),
                         _pct(start_acc(part)), _pct(s.final_acc), _pts(s.cnn_acc, s.final_acc),
                         _pct(s.confirmed_acc), _pct(s.escalation_rate), f"{s.avg_questions:.3f}"])
    _table(["farmer", "cases", "images", "runs", "CNN alone", "start belief", "after questions",
            "gain (points)", "confirmed: correct", "escalated", "avg questions"], rows)

    print("### Hard pairs: target +10 points\n")
    rows = []
    for f, res in by_farmer.items():
        for pair in TOP_PAIRS:
            part = in_pair(res, pair)
            asked = [r for r in part if r.questions_asked]
            s, a = summarise(part), summarise(asked)
            rows.append([f, " / ".join(pair), str(len({r.image_id for r in part})), _pct(s.cnn_acc),
                         _pct(s.final_acc), _pts(s.cnn_acc, s.final_acc),
                         f"{100 * (1 - s.cnn_acc):.1f}", "**met**" if target_met(part) else "**NOT MET**",
                         str(len({r.image_id for r in asked})), _pct(a.cnn_acc), _pct(start_acc(asked)),
                         _pct(a.final_acc), _pts(a.cnn_acc, a.final_acc)])
    _table(["farmer", "pair", "images", "CNN alone", "after questions", "gain", "largest possible gain",
            "+10 target", "questioned images", "questioned: CNN", "questioned: start",
            "questioned: after", "questioned: gain"], rows)

    print("### With photo: per class\n")
    for f, res in by_farmer.items():
        print(f"{f}:\n")
        _table(["true class", "images", "CNN alone", "after questions", "gain", "confirmed: correct",
                "escalated", "avg questions", "questioned images"],
               [[c, str(len({r.image_id for r in res if r.true_class == c})), _pct(s.cnn_acc),
                 _pct(s.final_acc), _pts(s.cnn_acc, s.final_acc), _pct(s.confirmed_acc),
                 _pct(s.escalation_rate), f"{s.avg_questions:.3f}",
                 str(len({r.image_id for r in res if r.true_class == c and r.questions_asked}))]
                for c, s in by_class(res).items()])
    report_questions("With photo", by_farmer, questions)


def report_questions(title: str, by_farmer: dict[str, list[CaseResult]], questions: Sequence[str]) -> None:
    print(f"### {title}: per question\n")
    never = set(questions)
    for f, res in by_farmer.items():
        stats = question_stats(res, questions)
        never &= {q for q, s in stats.items() if not s.asked}
        print(f"{f}:\n")
        _table(["question", "times asked", "images", "avg gain (bits)", "top-1 before -> after it",
                "change", "final top-1 when asked", "when other questions were asked", "flag"],
               [[q, str(s.asked), str(s.images), "-" if s.mean_gain is None else f"{s.mean_gain:.3f}",
                 f"{_pct(s.before)} -> {_pct(s.after)}", _pts(s.before, s.after), _pct(s.final_asked),
                 _pct(s.final_not_asked),
                 "never asked" if not s.asked else "ACCURACY DROPS" if s.after < s.before else ""]
                for q, s in sorted(stats.items(), key=lambda kv: -kv[1].asked)])
    print(f"Never asked by any farmer: {', '.join(sorted(never)) or 'none'}\n")


def report_symptom(by_farmer: dict[str, list[CaseResult]], questions: Sequence[str]) -> None:
    print("### Symptom-only: overall\n")
    rows = []
    for f, res in by_farmer.items():
        for stage in ("all", *STAGES):
            part = [r for r in res if stage in ("all", r.stage)]
            s = summarise(part)
            rows.append([f, stage, str(s.n), _pct(s.final_acc), _pct(s.escalation_rate),
                         _pct(s.confirmed_acc), f"{s.avg_questions:.2f}"])
    _table(["farmer", "stage", "runs", "top-1 at the end", "escalated", "confirmed: correct",
            "avg questions"], rows)

    print("### Symptom-only: per class\n")
    classes = [by_class(res) for res in by_farmer.values()]
    _table(["true class", *(f"{f}: {x}" for f in by_farmer for x in ("top-1", "escalated"))],
           [[c, *(_pct(v) for t in classes for v in (t[c].final_acc, t[c].escalation_rate))]
            for c in classes[0]])

    print("### Symptom-only: which question comes 1st, 2nd, 3rd (honest)\n")
    rows = []
    for stage in STAGES:
        part = [r for r in by_farmer["honest"] if r.stage == stage]
        for i in range(3):
            c = Counter(q[i] for r in part if len(q := r.question_ids.split(";")) > i and q[i])
            rows.append([stage, str(i + 1), ", ".join(f"{q} {100 * n / len(part):.0f}%" for q, n in c.most_common(5))])
    _table(["stage", "position", "share of the runs at that stage"], rows)
    print("Broad questions, position counts (honest): " + "; ".join(
        f"{b}: " + ", ".join(str(sum(r.question_ids.split(";")[i:i + 1] == [b]
                                     for r in by_farmer["honest"])) for i in range(3))
        for b in BROAD) + "\n")
    report_questions("Symptom-only", by_farmer, questions)


def job(args: tuple) -> list[CaseResult]:
    kind, symptom_only, repeats, seed, likelihoods, preds, n = args
    repo = InMemoryKnowledgeRepo(likelihoods)
    rows = assign_stages(load_rows(preds, sorted(repo.diseases())), seed)[:n]
    return run(rows, repo, EngineConfig(), make_farmer(kind), repeats, seed, symptom_only)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repeats", type=int, default=20)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--first", type=int, default=None, help="only the first N images (a quick check)")
    ap.add_argument("--likelihoods", type=Path, default=ROOT / "knowledge" / "likelihoods.csv")
    ap.add_argument("--preds", type=Path, default=ROOT / "training" / "preds_test.csv")
    ap.add_argument("--out-dir", type=Path, default=ROOT / "engine" / "reports")
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]

    jobs = [(f, s) for s in (True, False) for f in FARMERS]
    with ProcessPoolExecutor(a.workers) as pool:
        done = dict(zip(jobs, pool.map(
            job, [(f, s, a.repeats, a.seed, a.likelihoods, a.preds, a.first) for f, s in jobs])))
    for (f, s), res in done.items():
        write_csv(res, a.out_dir / f"full_{'symptom' if s else 'image'}_{f}_{date.today().isoformat()}.csv")

    questions = InMemoryKnowledgeRepo(a.likelihoods).questions()
    print(f"{sum(map(len, done.values()))} runs, seed {a.seed}, {a.repeats} repeats\n")
    report_image({f: done[f, False] for f in FARMERS}, questions)
    report_symptom({f: done[f, True] for f in FARMERS}, questions)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
