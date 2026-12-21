"""Day 11: threshold sweep, engine/reports/threshold_sweep.{csv,md,png}.

Usage (from the repo root):
    python -m engine.sim.sweep [--repeats 3] [--seed 42] [--workers 8]

Grid: confirm_threshold 0.70..0.95 (step 0.05) x min_info_gain_bits {0.01, 0.02, 0.05}
x ood_max_prob {0.30, 0.40, 0.50} = 54 settings, on both photo sets, for the honest and
the mistaken farmer.  T is never applied (both CSVs already hold softmax(logits / T)).

No overfitting: every photo is put in the TUNING or the HOLD-OUT half once (seeded, split
inside each disease class so both halves have the same class mix; the hard-photo copies
of one source photo always go together with that photo's half).  The setting is chosen
from the tuning half only, with a rule that is written down before the hold-out numbers
are looked at (SELECTION below); the hold-out half is only used to report.
"""

from __future__ import annotations

import argparse
import csv
import random
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, replace
from pathlib import Path

from engine_interface import EngineConfig

import engine  # noqa: F401  (puts docs/contracts on sys.path)
from engine.knowledge import InMemoryKnowledgeRepo
from engine.sim.farmer import make_farmer
from engine.sim.harness import CaseResult, assign_stages, load_rows, run
from engine.sim.report_v1 import cell, pct
from engine.sim.run import ROOT

OUT = ROOT / "engine" / "reports"
SETS = ("clean", "hard")
FARMERS = ("honest", "mistaken")
CONFIRM = (0.70, 0.75, 0.80, 0.85, 0.90, 0.95)
GAIN = (0.01, 0.02, 0.05)
OOD = (0.30, 0.40, 0.50)
DEFAULT = EngineConfig()  # 0.85 / 0.02 / 0.40

# SELECTION (fixed before the hold-out numbers were looked at), applied to the TUNING half,
# mistaken farmer, and required on BOTH sets (the worse of the two counts):
#   1. keep settings whose escalation rate is at most ESC_CAP;
#   2. keep settings whose "confirmed wrong with 0 questions" rate is at most the default's;
#   3. of those, the highest accuracy of confirmed cases; settings within TIE of the best
#      count as equal, and the one closest to the current default wins.
ESC_CAP = 0.15
TIE = 0.002


def split_halves(rows, seed: int, source=lambda image_id: image_id) -> dict[str, str]:
    """image_id -> "tuning" / "holdout".  Stratified by label, grouped by source photo."""
    by_label: dict[str, list[str]] = defaultdict(list)
    for r in rows:
        by_label[r.label].append(r)
    half: dict[str, str] = {}
    for label in sorted(by_label):
        sources = sorted({source(r.image_id) for r in by_label[label]})
        random.Random(f"{seed}:split:{label}").shuffle(sources)
        for i, s in enumerate(sources):
            half[s] = "tuning" if i % 2 == 0 else "holdout"
    return {r.image_id: half[source(r.image_id)] for rows_ in by_label.values() for r in rows_}


def src_hard(image_id: str) -> str:
    return image_id.split("__")[0]


@dataclass(frozen=True)
class Setting:
    confirm: float
    gain: float
    ood: float

    def cfg(self) -> EngineConfig:
        return replace(DEFAULT, confirm_threshold=self.confirm, min_info_gain_bits=self.gain,
                       ood_max_prob=self.ood)

    def distance(self) -> float:
        return (abs(self.confirm - DEFAULT.confirm_threshold) / 0.05 + abs(self.gain - DEFAULT.min_info_gain_bits)
                / 0.01 + abs(self.ood - DEFAULT.ood_max_prob) / 0.10)


def job(args):
    s, farmer, rows, repeats, seed, likelihoods = args
    repo = InMemoryKnowledgeRepo(likelihoods)
    return run(rows, repo, s.cfg(), make_farmer(farmer), repeats, seed)


def metrics(res: list[CaseResult]) -> dict:
    c = cell(res)
    return {"runs": c.runs, "images": c.images, "confirmed_acc": c.conf_correct, "escalated": c.escalated,
            "wrong0_runs": c.wrong0, "wrong0_rate": c.wrong0_rate, "avg_q": c.avg_q, "top1": c.after}


def choose(table: dict, settings: list[Setting]) -> tuple[Setting, str]:
    """Pick from the tuning half only.  table[(setting, set, farmer, half)] -> metrics."""
    def get(s, st):
        return table[s, st, "mistaken", "tuning"]
    ok = [s for s in settings
          if all(get(s, st)["escalated"] <= ESC_CAP for st in SETS)
          and all(get(s, st)["wrong0_rate"] <= get(DEFAULT_SETTING, st)["wrong0_rate"] + 1e-12 for st in SETS)]
    note = ""
    if not ok:
        ok, note = list(settings), " (no setting met the escalation cap and the wrong-with-0-questions rule; used all)"
    def score(s):
        return min(get(s, st)["confirmed_acc"] or 0 for st in SETS)
    best = max(score(s) for s in ok)
    near = [s for s in ok if score(s) >= best - TIE]
    return min(near, key=lambda s: (s.distance(), -score(s))), note


DEFAULT_SETTING = Setting(DEFAULT.confirm_threshold, DEFAULT.min_info_gain_bits, DEFAULT.ood_max_prob)


def chart(table: dict, chosen: Setting, path: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(8.2, 5.4))
    colours = {"clean": "#1b7f4c", "hard": "#c0392b"}
    for st in SETS:
        pts = [(table[Setting(c, DEFAULT.min_info_gain_bits, DEFAULT.ood_max_prob), st, "mistaken", "holdout"], c)
               for c in CONFIRM]
        xs = [100 * m["escalated"] for m, _ in pts]
        ys = [100 * m["confirmed_acc"] for m, _ in pts]
        ax.plot(xs, ys, "-o", color=colours[st], label="Clean test photos" if st == "clean" else "Hard photos (synthetic)")
        for x, y, (_, c) in zip(xs, ys, pts):
            ax.annotate(f"{c:.2f}", (x, y), textcoords="offset points", xytext=(5, -11 if st == "clean" else 6),
                        fontsize=8, color=colours[st])
        for x, y, (_, c) in zip(xs, ys, pts):
            if abs(c - chosen.confirm) < 1e-9:
                ax.plot([x], [y], "o", ms=13, mfc="none", mec="black", mew=1.6)
    ax.set_xlabel("Escalation rate, % of cases sent to an expert (lower is better)")
    ax.set_ylabel("Accuracy of confirmed cases, % (higher is better)")
    ax.set_title("Confirm threshold trade-off, hold-out half, mistaken farmer\n"
                 f"(min info gain {DEFAULT.min_info_gain_bits}, OOD cut-off {DEFAULT.ood_max_prob}; "
                 f"circled = recommended {chosen.confirm:.2f})", fontsize=10)
    ax.grid(alpha=0.3)
    ax.legend(loc="lower right", frameon=False)
    fig.tight_layout()
    fig.savefig(path, dpi=140)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--likelihoods", type=Path, default=ROOT / "knowledge" / "likelihoods.csv")
    ap.add_argument("--clean", type=Path, default=ROOT / "training" / "preds_test.csv")
    ap.add_argument("--hard", type=Path, default=OUT / "preds_hard.csv")
    ap.add_argument("--limit", type=int, default=0, help="debug: only the first N settings")
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]

    repo = InMemoryKnowledgeRepo(a.likelihoods)
    diseases = sorted(repo.diseases())
    rows, half = {}, {}
    for st, p, src in (("clean", a.clean, lambda i: i), ("hard", a.hard, src_hard)):
        rows[st] = assign_stages(load_rows(p, diseases), a.seed)
        half[st] = split_halves(rows[st], a.seed, src)

    settings = [Setting(c, g, o) for c in CONFIRM for g in GAIN for o in OOD]
    if a.limit:
        settings = settings[:a.limit]
    keys = [(s, st, f) for s in settings for st in SETS for f in FARMERS]
    with ProcessPoolExecutor(a.workers) as pool:
        out = list(pool.map(job, [(s, f, rows[st], a.repeats, a.seed, a.likelihoods) for s, st, f in keys],
                            chunksize=1))

    table, overall = {}, {}
    for (s, st, f), res in zip(keys, out):
        for h in ("tuning", "holdout"):
            part = [r for r in res if half[st][r.image_id] == h]
            table[s, st, f, h] = metrics(part)
    if a.limit:
        print("debug run, no selection")
        return 0

    chosen, note = choose(table, settings)
    tag = ("**recommended**" if True else "")

    with (OUT / "threshold_sweep.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["half", "set", "farmer", "confirm_threshold", "min_info_gain_bits", "ood_max_prob", "images",
                    "runs", "confirmed_accuracy", "escalation_rate", "confirmed_wrong_0_questions_runs",
                    "confirmed_wrong_0_questions_rate", "avg_questions", "top1_after_questions"])
        for (s, st, f, h), m in sorted(table.items(), key=lambda kv: (kv[0][3], kv[0][1], kv[0][2], kv[0][0].confirm,
                                                                    kv[0][0].gain, kv[0][0].ood)):
            w.writerow([h, st, f, s.confirm, s.gain, s.ood, m["images"], m["runs"], f"{m['confirmed_acc']:.4f}",
                        f"{m['escalated']:.4f}", m["wrong0_runs"], f"{m['wrong0_rate']:.4f}", f"{m['avg_q']:.3f}",
                        f"{m['top1']:.4f}"])
    chart(table, chosen, OUT / "threshold_tradeoff.png")

    def tbl(h, st, f, vary):
        fixed = {"confirm": DEFAULT.confirm_threshold, "gain": DEFAULT.min_info_gain_bits, "ood": DEFAULT.ood_max_prob}
        lines = ["| setting | confirmed accuracy | escalation | confirmed wrong, 0 questions | avg questions |",
                 "|---|---|---|---|---|"]
        vals = {"confirm": CONFIRM, "gain": GAIN, "ood": OOD}[vary]
        for v in vals:
            k = dict(fixed, **{vary: v})
            s = Setting(k["confirm"], k["gain"], k["ood"])
            m = table[s, st, f, h]
            mark = " (default)" if v == fixed[vary] else ""
            lines.append(f"| {vary} {v}{mark} | {pct(m['confirmed_acc'])} | {pct(m['escalated'])} | "
                         f"{m['wrong0_runs']} ({pct(m['wrong0_rate'])}) | {m['avg_q']:.2f} |")
        return "\n".join(lines) + "\n"

    md = ["# Threshold sweep (member C, engine)\n",
          f"Seed {a.seed}, {a.repeats} repeats per image and farmer; `python -m engine.sim.sweep`. "
          "T is never applied. Full grid (54 settings x 2 sets x 2 farmers, both halves): `threshold_sweep.csv`.\n",
          f"**Split.** Each set is cut once into a tuning half and a hold-out half (seeded, inside each disease "
          f"class; hard-photo copies stay with their source photo). Chosen on tuning, reported on hold-out. "
          f"Images: " + ", ".join(f"{st} {table[DEFAULT_SETTING, st, 'honest', 'tuning']['images']} / "
                                  f"{table[DEFAULT_SETTING, st, 'honest', 'holdout']['images']}" for st in SETS)
          + " (tuning / hold-out).\n",
          f"**Selection rule** (written before the hold-out was looked at; tuning half, mistaken farmer, the worse of "
          f"clean and hard): escalation at most {pct(ESC_CAP)}; confirmed-wrong-with-0-questions no higher than the "
          f"default's; then the highest accuracy of confirmed cases; settings within {100 * TIE:.1f} point count as "
          f"equal and the one closest to the default wins.{note}\n",
          f"**Chosen:** confirm_threshold {chosen.confirm:.2f}, min_info_gain_bits {chosen.gain}, "
          f"ood_max_prob {chosen.ood}.\n"]
    for h in ("tuning", "holdout"):
        md.append(f"## {h.capitalize()} half\n")
        for f in FARMERS:
            for st in SETS:
                md.append(f"### {st.capitalize()} set, {f} farmer\n")
                for vary in ("confirm", "gain", "ood"):
                    md.append(f"One at a time: {vary} varies, the other two at the default.\n\n" + tbl(h, st, f, vary))
    md.append("## Chosen setting against the default, hold-out half\n")
    md.append("| set | farmer | setting | confirmed accuracy | escalation | confirmed wrong, 0 questions | avg questions |\n"
              "|---|---|---|---|---|---|---|")
    for st in SETS:
        for f in FARMERS:
            for name, s in (("default", DEFAULT_SETTING), ("chosen", chosen)):
                m = table[s, st, f, "holdout"]
                md.append(f"| {st} | {f} | {name} ({s.confirm:.2f} / {s.gain} / {s.ood}) | {pct(m['confirmed_acc'])} | "
                          f"{pct(m['escalated'])} | {m['wrong0_runs']} ({pct(m['wrong0_rate'])}) | {m['avg_q']:.2f} |")
    (OUT / "threshold_sweep.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"chosen: {chosen}{note}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
