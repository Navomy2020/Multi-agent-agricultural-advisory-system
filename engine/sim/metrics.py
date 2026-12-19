"""C4 metrics over a list of ``CaseResult``.

* top-1 accuracy, CNN alone (argmax of the calibrated softmax) against after the
  questions (the confirmed disease, or for an escalation the argmax of the final
  posterior), overall and for each top confused pair;
* escalation rate;
* accuracy of the confirmed cases only;
* average number of questions asked;
* a per-class table.

A pair's cases are those whose true class AND CNN top-1 are both in the pair, so
the row shows how often the questions settle that confusion.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from engine.sim.harness import CaseResult

# The top 5 confused pairs, engine/NOTES.md "Day 4" (same list as review_b4.py).
TOP_PAIRS: list[tuple[str, str]] = [
    ("tungro", "blast"),
    ("downy_mildew", "brown_spot"),
    ("bacterial_panicle_blight", "normal"),
    ("downy_mildew", "blast"),
    ("normal", "tungro"),
]


@dataclass(frozen=True)
class Summary:
    n: int
    cnn_acc: float
    final_acc: float
    escalation_rate: float
    confirmed_acc: float | None  # None when nothing was confirmed
    avg_questions: float
    max_questions: int


def _mean(xs: Sequence[float]) -> float:
    return sum(xs) / len(xs) if xs else float("nan")


def summarise(results: Sequence[CaseResult]) -> Summary:
    conf = [r for r in results if r.decision == "confirm"]
    return Summary(
        n=len(results),
        cnn_acc=_mean([r.cnn_top1 == r.true_class for r in results]),
        final_acc=_mean([r.final_disease == r.true_class for r in results]),
        escalation_rate=_mean([r.decision == "escalate" for r in results]),
        confirmed_acc=_mean([r.final_disease == r.true_class for r in conf]) if conf else None,
        avg_questions=_mean([r.questions_asked for r in results]),
        max_questions=max((r.questions_asked for r in results), default=0),
    )


def by_pair(results: Sequence[CaseResult]) -> dict[tuple[str, str], Summary]:
    return {
        pair: summarise([r for r in results if {r.true_class, r.cnn_top1} <= set(pair)])
        for pair in TOP_PAIRS
    }


def by_class(results: Sequence[CaseResult]) -> dict[str, Summary]:
    classes = sorted({r.true_class for r in results})
    return {c: summarise([r for r in results if r.true_class == c]) for c in classes}


def _pct(x: float | None) -> str:
    return "-" if x is None or math.isnan(x) else f"{100 * x:.1f}%"


def _line(name: str, s: Summary) -> str:
    if not s.n:
        return f"| {name} | 0 | - | - | - | - | - |"
    return (f"| {name} | {s.n} | {_pct(s.cnn_acc)} | {_pct(s.final_acc)} | "
            f"{_pct(s.escalation_rate)} | {_pct(s.confirmed_acc)} | {s.avg_questions:.2f} |")


HEADER = ("| | cases | CNN top-1 | after questions | escalated | confirmed: correct "
          "| avg questions |\n|---|---:|---:|---:|---:|---:|---:|")


def report(results: Sequence[CaseResult], title: str) -> str:
    """Markdown report: overall, top confused pairs, per class."""
    s = summarise(results)
    reasons: dict[str, int] = {}
    for r in results:
        if r.reason:
            reasons[r.reason] = reasons.get(r.reason, 0) + 1
    images = len({r.image_id for r in results})
    out = [f"### {title}", "",
           (f"{images} images, {s.n} cases. Most questions in one case: {s.max_questions}. "
            f"Escalation reasons: {reasons or 'none'}."), "", HEADER, _line("**all**", s), ""]
    out += ["Top confused pairs (true class and CNN top-1 both in the pair):", "", HEADER]
    out += [_line(f"{a} / {b}", p) for (a, b), p in by_pair(results).items()]
    out += ["", "Per class (true class):", "", HEADER]
    out += [_line(c, p) for c, p in by_class(results).items()]
    return "\n".join(out)
