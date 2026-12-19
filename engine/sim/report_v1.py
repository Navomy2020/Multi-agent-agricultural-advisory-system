"""Day 10: the final simulation report, engine/reports/simulation_v1.md.

Usage (from the repo root):
    python engine/scripts/hard_photo_preds.py          # once: CNN on the gate-passing copies
    python -m engine.sim.report_v1 [--repeats 20] [--seed 42] [--workers 4]

Two sets, always reported separately:
  clean : training/preds_test.csv
  hard  : engine/reports/preds_hard.csv (synthetic copies that pass the input gate)
Three simulated farmers (honest, unsure, mistaken) on both; the symptom-only path
(no CNN) on the clean set's labels and stages.  T is never applied here: both CSVs
already hold softmax(logits / T).

Counting rule: an escalation is NOT a diagnosis.  "After questions top-1" is the share
of all runs that ended in a Confirm of the true disease; an escalated run is a miss
there and has its own column.  "CNN alone" is the argmax of the CNN probabilities over
the same runs.  The text between <!-- summary --> and <!-- /summary --> in an existing
report is kept when the script runs again (it is written by hand).
"""

from __future__ import annotations

import argparse
import pickle
import sys
from collections import Counter, defaultdict
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from engine_interface import EngineConfig

import engine  # noqa: F401  (puts docs/contracts on sys.path)
from engine.knowledge import NOT_SURE, InMemoryKnowledgeRepo
from engine.sim.farmer import make_farmer
from engine.sim.harness import CaseResult, assign_stages, load_rows, run
from engine.sim.metrics import TOP_PAIRS
from engine.sim.run import ROOT

FARMERS = ("honest", "unsure", "mistaken")
SETS = ("clean", "hard")
TARGET = 0.10
OUT = ROOT / "engine" / "reports"
SUMMARY_OPEN, SUMMARY_CLOSE = "<!-- summary -->", "<!-- /summary -->"


# ---------------------------------------------------------------- numbers
def pct(x: float | None) -> str:
    return "-" if x is None else f"{100 * x:.1f}%"


def pts(a: float, b: float) -> str:
    return f"{100 * (b - a):+.1f}"


def is_hit(r: CaseResult) -> bool:
    """Confirmed the true disease.  An escalation is never a hit."""
    return r.decision == "confirm" and r.final_disease == r.true_class


@dataclass(frozen=True)
class Cell:
    runs: int
    images: int
    cnn: float
    after: float
    escalated: float
    conf_correct: float | None
    wrong0: int
    wrong0_rate: float
    avg_q: float


def cell(res: Sequence[CaseResult]) -> Cell:
    n = len(res)
    conf = [r for r in res if r.decision == "confirm"]
    wrong0 = sum(r.questions_asked == 0 and r.final_disease != r.true_class and r.decision == "confirm"
                 for r in res)
    return Cell(
        n, len({r.image_id for r in res}),
        sum(r.cnn_top1 == r.true_class for r in res) / n,
        sum(map(is_hit, res)) / n,
        sum(r.decision == "escalate" for r in res) / n,
        sum(r.final_disease == r.true_class for r in conf) / len(conf) if conf else None,
        wrong0, wrong0 / n,
        sum(r.questions_asked for r in res) / n,
    )


def in_pair(res: Sequence[CaseResult], pair: tuple[str, str]) -> list[CaseResult]:
    return [r for r in res if {r.true_class, r.cnn_top1} <= set(pair)]


def table(head: list[str], rows: list[list[str]]) -> str:
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    out += ["| " + " | ".join(r) + " |" for r in rows]
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------- running
def job(args: tuple) -> list[CaseResult]:
    farmer, preds, symptom_only, repeats, seed, likelihoods = args
    repo = InMemoryKnowledgeRepo(likelihoods)
    rows = assign_stages(load_rows(preds, sorted(repo.diseases())), seed)
    return run(rows, repo, EngineConfig(), make_farmer(farmer), repeats, seed, symptom_only)


# ---------------------------------------------------------------- sections
def section_overall(done: dict) -> str:
    out = []
    for s in SETS:
        rows = []
        for f in FARMERS:
            c = cell(done[s, f, False])
            rows.append([f, str(c.images), str(c.runs), pct(c.cnn), pct(c.after), pts(c.cnn, c.after),
                         pct(c.escalated), pct(c.conf_correct), f"{c.wrong0} ({pct(c.wrong0_rate)})",
                         f"{c.avg_q:.2f}"])
        out.append(f"### {s.capitalize()} set\n\n" + table(
            ["farmer", "images", "runs", "CNN alone top-1", "after questions top-1", "change (points)",
             "escalated", "confirmed correct", "confirmed wrong, 0 questions", "avg questions"], rows))
    return "".join(out)


def pair_rows(done: dict, s: str) -> list[list[str]]:
    rows = []
    for f in FARMERS:
        for pair in TOP_PAIRS:
            part = in_pair(done[s, f, False], pair)
            if not part:
                rows.append([f, " / ".join(pair)] + ["0"] + ["-"] * 10)
                continue
            c = cell(part)
            asked = [r for r in part if r.questions_asked]
            q = cell(asked) if asked else None
            met = c.after - c.cnn >= TARGET - 1e-9
            qmet = q is not None and q.after - q.cnn >= TARGET - 1e-9
            rows.append([
                f, " / ".join(pair), str(c.images), pct(c.cnn), pct(c.after), pts(c.cnn, c.after),
                f"{100 * (1 - c.cnn):.1f}", "**met**" if met else "**NOT met**",
                str(q.images) if q else "0", pct(q.cnn) if q else "-", pct(q.after) if q else "-",
                pts(q.cnn, q.after) if q else "-", ("**met**" if qmet else "**NOT met**") if q else "-"])
    return rows


def section_pairs(done: dict) -> str:
    head = ["farmer", "pair", "images", "before (CNN alone)", "after questions", "change (points)",
            "headroom (points)", "+10 points", "questioned images", "questioned: before",
            "questioned: after", "questioned: change", "questioned: +10 points"]
    return "".join(f"### {s.capitalize()} set\n\n" + table(head, pair_rows(done, s)) for s in SETS)


def question_stats(res: Sequence[CaseResult], questions: Sequence[str]) -> dict:
    gains, before, after = defaultdict(list), defaultdict(list), defaultdict(list)
    wrong_moves: dict[str, Counter] = defaultdict(Counter)
    for r in res:
        if not r.questions_asked:
            continue
        path = r.top1_path.split(";")
        for i, (q, g) in enumerate(zip(r.question_ids.split(";"), r.info_gains.split(";"))):
            gains[q].append(float(g))
            b, a = path[i] == r.true_class, path[i + 1] == r.true_class
            before[q].append(b)
            after[q].append(a)
            if b and not a:
                wrong_moves[q][f"{r.true_class} -> {path[i + 1]}"] += 1
    return {q: (len(gains[q]), sum(gains[q]) / len(gains[q]) if gains[q] else None,
                sum(before[q]) / len(before[q]) if before[q] else None,
                sum(after[q]) / len(after[q]) if after[q] else None, wrong_moves[q]) for q in questions}


def action(q: str, stats: tuple, never_all: bool, repo: InMemoryKnowledgeRepo) -> tuple[str, str]:
    asked, _, b, a, moves = stats
    if never_all:
        spread = max(
            (max(repo.likelihood(d, q, o) for d in repo.diseases())
             - min(repo.likelihood(d, q, o) for d in repo.diseases()))
            for o in repo.options(q) if o != NOT_SURE)
        st = ",".join(sorted(repo.question_stages(q)))
        return ("never asked",
                f"No run chose it. Largest likelihood gap between diseases for one option is {spread:.2f}; "
                f"stages: {st}. Make its options separate the confused diseases more, or drop it.")
    if not asked:
        return ("not asked in this set", "")
    if b is not None and a < b - 1e-9:
        top = ", ".join(f"{k} ({v}x)" for k, v in moves.most_common(2))
        return ("ACCURACY DROPS",
                f"Belief moves the wrong way; most common: {top or 'n/a'}. Review this question's likelihood "
                f"rows for those diseases (an option level that favours the wrong one).")
    return ("", "")


def section_questions(done: dict, repo: InMemoryKnowledgeRepo) -> tuple[str, list[str]]:
    questions = sorted(repo.questions())
    asked_any = {q for res in done.values() for r in res for q in r.question_ids.split(";") if q}
    never = [q for q in questions if q not in asked_any]
    out = [f"Questions asked in no run at all (any farmer, any path, either set): "
           f"{', '.join(never) or 'none'}.\n\n"]
    for title, key in (("Clean set, with photo, honest farmer", ("clean", "honest", False)),
                       ("Hard photos, with photo, honest farmer", ("hard", "honest", False)),
                       ("Symptom-only path, honest farmer", ("clean", "honest", True))):
        st = question_stats(done[key], questions)
        rows = []
        for q in sorted(questions, key=lambda q: -st[q][0]):
            n, g, b, a, _ = st[q]
            flag, act = action(q, st[q], q in never, repo)
            rows.append([q, str(n), "-" if g is None else f"{g:.3f}",
                         "-" if b is None else f"{pct(b)} -> {pct(a)}",
                         "-" if b is None else pts(b, a), flag, act])
        out.append(f"### {title}\n\n" + table(
            ["question", "times asked", "avg information gain (bits)", "top-1 before -> after it",
             "change (points)", "flag", "suggested action for B"], rows))
    return "".join(out), never


def section_symptom(done: dict) -> str:
    rows = []
    for f in FARMERS:
        res = done["clean", f, True]
        n = len(res)
        conf = [r for r in res if r.decision == "confirm"]
        rows.append([f, str(n), pct(sum(map(is_hit, res)) / n), pct(sum(r.decision == "escalate" for r in res) / n),
                     pct(sum(r.final_disease == r.true_class for r in conf) / len(conf) if conf else None),
                     f"{sum(r.questions_asked for r in res) / n:.2f}"])
    return table(["farmer", "runs", "top-1 (confirmed and right)", "escalated", "confirmed correct",
                  "avg questions"], rows)


def chart(done: dict, path: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    names = [" /\n".join(p) for p in TOP_PAIRS]
    series = [("CNN alone (before)", "#9aa5b1", None), ("honest", "#1b7f4c", "honest"),
              ("unsure", "#d98e04", "unsure"), ("mistaken", "#c0392b", "mistaken")]
    fig, axes = plt.subplots(1, 2, figsize=(14, 5.2), sharey=True)
    w = 0.2
    for ax, s in zip(axes, SETS):
        for k, (label, colour, f) in enumerate(series):
            vals = []
            for pair in TOP_PAIRS:
                part = [r for r in in_pair(done[s, f or "honest", False], pair) if r.questions_asked]
                vals.append(100 * (cell(part).cnn if f is None else cell(part).after) if part else 0)
            xs = [i + (k - 1.5) * w for i in range(len(TOP_PAIRS))]
            ax.bar(xs, vals, w, label=label if s == "clean" else None, color=colour)
        counts = [len({r.image_id for r in in_pair(done[s, "honest", False], p) if r.questions_asked})
                  for p in TOP_PAIRS]
        ax.set_xticks(range(len(TOP_PAIRS)))
        ax.set_xticklabels([f"{n}\n({c} images)" for n, c in zip(names, counts)], fontsize=8)
        ax.set_title(("Clean test photos" if s == "clean" else "Hard photos (synthetic, pass the gate)"))
        ax.set_ylim(0, 105)
        ax.grid(axis="y", alpha=0.3)
    axes[0].set_ylabel("top-1 correct, % of runs that got a question\n(an escalation counts as a miss)")
    fig.legend(loc="lower center", ncol=4, frameon=False)
    fig.suptitle("Accuracy before vs after the questions, per confused pair (only the cases where the engine asked)")
    fig.tight_layout(rect=(0, 0.07, 1, 0.95))
    fig.savefig(path, dpi=140)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repeats", type=int, default=20)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--likelihoods", type=Path, default=ROOT / "knowledge" / "likelihoods.csv")
    ap.add_argument("--clean", type=Path, default=ROOT / "training" / "preds_test.csv")
    ap.add_argument("--hard", type=Path, default=OUT / "preds_hard.csv")
    ap.add_argument("--cache", type=Path, default=None, help="pickle of the runs; reused if it exists")
    ap.add_argument("--out", type=Path, default=OUT / "simulation_v1.md")
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]

    paths = {"clean": a.clean, "hard": a.hard}
    jobs = [(s, f, False) for s in SETS for f in FARMERS] + [("clean", f, True) for f in FARMERS]
    if a.cache and a.cache.exists():
        done = pickle.loads(a.cache.read_bytes())
    else:
        with ProcessPoolExecutor(a.workers) as pool:
            done = dict(zip(jobs, pool.map(job, [(f, paths[s], so, a.repeats, a.seed, a.likelihoods)
                                                  for s, f, so in jobs])))
        if a.cache:
            a.cache.write_bytes(pickle.dumps(done))
    repo = InMemoryKnowledgeRepo(a.likelihoods)
    png = a.out.with_name("simulation_v1_pairs.png")
    chart(done, png)
    qsec, never = section_questions(done, repo)

    kept = ""
    if a.out.exists():
        t = a.out.read_text("utf-8")
        if SUMMARY_OPEN in t and SUMMARY_CLOSE in t:
            kept = t.split(SUMMARY_OPEN)[1].split(SUMMARY_CLOSE)[0].strip()
    n_clean = len({r.image_id for r in done['clean', 'honest', False]})
    n_hard = len({r.image_id for r in done['hard', 'honest', False]})
    md = f"""# Simulation report v1 (member C, engine)

Generated {date.today().isoformat()} by `python -m engine.sim.report_v1` (seed {a.seed}, {a.repeats} repeats per image and farmer). Engine: `engine/engine.py` (the only engine on `main`), default `EngineConfig` (confirm at 0.85, at most 3 questions). Knowledge: `knowledge/likelihoods.csv`.

## Summary

{SUMMARY_OPEN}
{kept or "(to be written)"}
{SUMMARY_CLOSE}

## How to read the numbers

- **Two sets, never mixed.** *Clean* = the {n_clean} photos of `training/preds_test.csv`. *Hard photos* = {n_hard} synthetic copies (motion blur, Gaussian blur, dark, overexposed) that still pass `backend/app/ml/gate.py`; the CNN was run on them with `engine/scripts/hard_photo_preds.py` (`engine/reports/preds_hard.csv`).
- **Farmers** (simulated): *honest* answers from the table; *unsure* says "not sure" 30% of the time; *mistaken* gives a wrong option 20% of the time.
- **An escalation is not a diagnosis.** *After questions top-1* = share of all runs that ended in a Confirm of the true disease. An escalated run counts as a miss there and has its own column. *CNN alone* = the CNN's top class over the same runs. *Confirmed correct* = of the runs that were confirmed, the share that were right. *Confirmed wrong, 0 questions* = the CNN alone was confident (at or above 0.85), no question was asked, and it was wrong.
- A **pair**'s cases are the runs whose true disease AND CNN top class are both in the pair. Before = CNN alone on those runs; after = confirmed-and-right on those runs. Target: +10 points. Because the CNN is already right on most of these runs, the **headroom** (100 minus before) is small, so +10 points is only reachable on the *questioned* cases: the runs where the CNN was not confident and the engine asked at least one question. Both views are shown; the chart uses the questioned view.
- T is never applied here; both CSVs already hold the temperature-scaled probabilities. `ood=False` for every image (the gate verdict is not in the CSVs). The crop stage of each image is drawn at random (panicle blight: reproductive or ripening).

## 1. Overall

{section_overall(done)}
## 2. Confused pairs: before vs after

![accuracy before vs after per confused pair](simulation_v1_pairs.png)

The chart shows the *questioned* columns of the tables, all three farmers (grey = CNN alone on those same runs). A zero bar means no cases.

{section_pairs(done)}
## 3. Questions

Information gain is the expected gain in bits when the question was chosen. "Top-1 before -> after it" is the share of those asks after which the belief's top class was the true one, measured on the belief alone (before the stop rules). Accuracy flags use the honest farmer, so farmer mistakes do not look like bad questions.

{qsec}
## 4. Symptom-only path (no CNN)

The belief starts from the context prior only; labels and stages are those of the clean set.

{section_symptom(done)}
## 5. Limitations

1. **The simulated answers come from the same likelihood table the engine uses.** This shows whether the questions work IF the table is right. It cannot show that the table is right.
2. **No expert has reviewed the table.** Levels are B's drafts.
3. **The hard photos are synthetic**: script-made blur, darkness and overexposure of the clean test photos. They are not real phone photos taken in a field, and they come from only the 300 clean photos used to tune the gate.
4. The same clean photos were used to tune the gate, and the test photos come from the same dataset as the training photos. The CNN will probably be weaker in the field.
5. Only the images the CNN is unsure about reach a question, so pair and question rows can rest on few images (the images column shows how many). Repeats vary the answers, not the images.
6. Crop stages are drawn at random and the stage cut-offs (20, 55, 90 days) are placeholders. The context prior is flat and the season is always virippu.
7. Unsure 30% and mistaken 20% are assumptions, not measurements. Mistakes are random; real ones may lean one way.
"""
    a.out.write_text(md, encoding="utf-8")
    print(f"wrote {a.out} and {png}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
