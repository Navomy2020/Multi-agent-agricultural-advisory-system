"""Day 12 (C5): thresholds on the leak-free split, confident-wrong options, question check.

Usage (from the repo root), in this order:
    python -m engine.sim.c5 choose      # TUNING half only -> engine/reports/c5_choices.json
    python -m engine.sim.c5 evaluate    # hold-out half with those choices
    python -m engine.sim.c5 questions   # question statistics
Options: --repeats 20 --workers 8.  T is never applied (the CSVs hold softmax(logits / T)).

``choose`` drops every hold-out row before it runs anything, so no hold-out number can
influence a choice.  The rules below were written before any C5 result was seen.

Outputs in engine/reports/: c5_choices.json, c5_sweep.csv, c5_results.json,
c5_confident_wrong.csv, c5_questions.json.  Nothing from Day 10 or 11 is overwritten.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
from dataclasses import dataclass, replace
from functools import lru_cache
from zlib import crc32

import engine  # noqa: F401  (puts docs/contracts on sys.path)
import engine.engine as engine_module
from engine.engine import KrishimitraEngine
from engine.knowledge import InMemoryKnowledgeRepo
from engine import context, posterior
from engine.sim import harness
from engine.sim.c5_baseline import ROOT, SEED, load_sets
from engine.sim.c5_split import HOLDOUT, SPLIT_SEED, TUNING, source_photo
from engine.sim.farmer import make_farmer
from engine.sim.harness import CaseResult, run_case
from engine.sim.sweep import DEFAULT_SETTING, ESC_CAP, GAIN, OOD, SETS, TIE, Setting

OUT = ROOT / "engine" / "reports"
CONFIRM = (0.70, 0.75, 0.80, 0.85, 0.90, 0.95, 0.97, 0.98, 0.99)
FARMERS = ("honest", "mistaken")
CLASS_THRESHOLDS = (0.90, 0.95, 0.97, 0.98, 0.99)  # option (a), on top of the default 0.85
MIN_CLASS_PHOTOS = 2  # confused class: confirmed wrongly with 0 questions on this many tuning photos
MIN_PAIR_PHOTOS = 3  # known pair: CNN top class wrong between the two on this many tuning photos
FALLBACK = 3  # if nothing reaches the minimum: the top 3
SHARDS = 24


@dataclass(frozen=True)
class Variant:
    """One engine set-up: the contract's thresholds plus the two C5 options."""

    setting: Setting = DEFAULT_SETTING
    by_class: tuple[tuple[str, float], ...] = ()
    pairs: tuple[tuple[str, str], ...] = ()
    without: str = ""  # leave this question out (in memory only)
    symptom_only: bool = False


class WithoutQuestion(InMemoryKnowledgeRepo):
    """B's table with one question hidden.  Nothing is written to knowledge/."""

    hidden = ""

    def questions(self):
        return [q for q in super().questions() if q != self.hidden]


@lru_cache(maxsize=None)
def _data():
    repo = WithoutQuestion(ROOT / "knowledge" / "likelihoods.csv")
    return (repo, *load_sets(repo))


def _read_once(loader):
    kept = {}

    def load(path=None):
        if path not in kept:
            kept[path] = loader(path)
        return deepcopy(kept[path])

    return load


def use_cache() -> None:
    """Remember question choices and parsed config files in this process.  The functions
    are pure and the key holds every input, so results are identical; repeats and
    settings share the same beliefs.  The config files do not change during a run."""
    if getattr(engine_module.next_question, "cached", False):
        return
    choose_q, gain = engine_module.next_question, harness.expected_information_gain
    seen_q, seen_g = {}, {}

    def next_question(state, repo, cfg, stage=None):
        key = (tuple(state.posterior.items()), frozenset(state.asked), stage, cfg.eig_top_k, repo.hidden)
        if key not in seen_q:
            seen_q[key] = choose_q(state, repo, cfg, stage)
        return seen_q[key]

    def expected_information_gain(belief, question_id, repo, top_k=None):
        key = (tuple(belief.items()), question_id, top_k)
        if key not in seen_g:
            seen_g[key] = gain(belief, question_id, repo, top_k)
        return seen_g[key]

    # The loaders are imported by name into several modules, so replace each reference.
    for name in ("load_stages_config", "load_posterior_config"):
        for mod in (context, posterior, engine_module, harness):
            if hasattr(mod, name):
                setattr(mod, name, _read_once(getattr(mod, name)))
    next_question.cached = True
    engine_module.next_question = next_question
    harness.expected_information_gain = expected_information_gain


def simulate(v: Variant, st: str, farmer: str, halves: tuple[str, ...], repeats: int,
             shard: int | None = None) -> list[CaseResult]:
    """Same seeds and order as harness.run.  A case decided with no question has no
    randomness, so its other repeats are copies.  ``shard``: only that share of the
    SOURCE photos, so counts of distinct photos can be added over shards."""
    repo, rows, half = _data()
    repo.hidden = v.without
    eng = KrishimitraEngine(confirm_threshold_by_class=dict(v.by_class), ask_first_pairs=v.pairs)
    cfg, who, out = v.setting.cfg(), make_farmer(farmer), []
    for row in rows[st]:
        src = source_photo(row.image_id)
        if half[src] not in halves or (shard is not None and crc32(src.encode()) % SHARDS != shard):
            continue
        for k in range(repeats):
            rng = random.Random(f"{SEED}:{who.name}:{row.image_id}:{k}")
            r = run_case(row, repo, cfg, who, rng, k, eng, v.symptom_only)
            out.append(r)
            if not r.questions_asked:
                out += [replace(r, repeat=j) for j in range(1, repeats)]
                break
    return out


def wrong(r: CaseResult) -> bool:
    return r.decision == "confirm" and r.final_disease != r.true_class


def right(r: CaseResult) -> bool:
    return r.decision == "confirm" and r.final_disease == r.true_class


def wrong0(r: CaseResult) -> bool:
    return wrong(r) and r.questions_asked == 0


def counts(res: list[CaseResult]) -> dict[str, int]:
    """Plain counts; every rate in the report is one of these over another."""
    def imgs(f):
        return {r.image_id for r in res if f(r)}
    w0 = imgs(wrong0)
    return {
        "photos": len({source_photo(r.image_id) for r in res}), "images": len(imgs(lambda r: True)), "runs": len(res),
        "confirmed": sum(r.decision == "confirm" for r in res), "right": sum(map(right, res)),
        "wrong": sum(map(wrong, res)), "wrong_images": len(imgs(wrong)),
        "escalated": sum(r.decision == "escalate" for r in res),
        "escalated_images": len(imgs(lambda r: r.decision == "escalate")),
        "wrong0": sum(map(wrong0, res)), "wrong0_images": len(w0), "wrong0_photos": len({source_photo(i) for i in w0}),
        "questions": sum(r.questions_asked for r in res), "asked_images": len(imgs(lambda r: r.questions_asked > 0)),
        "max_questions": max((r.questions_asked for r in res), default=0),
    }


def shard_job(args) -> list:
    """All jobs for one share of the photos, so the cache is shared between settings."""
    jobs, shard, only_counts = args
    use_cache()
    out = [simulate(*j, shard) for j in jobs]
    return [counts(r) for r in out] if only_counts else out


def run_counts(pool, jobs: list) -> list[dict[str, int]]:
    parts = list(pool.map(shard_job, [(jobs, i, True) for i in range(SHARDS)]))
    return [{k: (max if k == "max_questions" else sum)(p[j][k] for p in parts) for k in parts[0][j]}
            for j in range(len(jobs))]


def run_results(pool, jobs: list) -> list[list[CaseResult]]:
    parts = list(pool.map(shard_job, [(jobs, i, False) for i in range(SHARDS)]))
    return [[r for p in parts for r in p[j]] for j in range(len(jobs))]


# ---------------------------------------------------------------- choosing (tuning half)
def pick(table: dict, settings: list, base, cap: float | None, distance) -> dict:
    """The Day 11 rule (sweep.choose) with the cap as an argument.  Mistaken farmer, the
    worse of the clean and hard set: escalation <= cap; confirmed-wrong-with-0-questions
    rate <= the default's; then best confirmed accuracy; within TIE the closest to the
    default wins."""
    def rate(s, st, a, b):
        c = table[s, st, "mistaken"]
        return c[a] / c[b] if c[b] else 0.0
    ok = [s for s in settings
          if (cap is None or all(rate(s, st, "escalated", "runs") <= cap for st in SETS))
          and all(rate(s, st, "wrong0", "runs") <= rate(base, st, "wrong0", "runs") + 1e-12 for st in SETS)]
    note = "" if ok else "no setting met the rule; all were used"
    ok = ok or list(settings)
    score = {s: min(rate(s, st, "right", "confirmed") for st in SETS) for s in ok}
    best = max(score.values())
    near = [s for s in ok if score[s] >= best - TIE]
    chosen = min(near, key=lambda s: (distance(s), -score[s]))
    return {"chosen": chosen, "eligible": len(ok), "of": len(settings), "best": max(ok, key=lambda s: score[s]),
            "tied": len(near), "note": note}


def top_or_min(photos: dict, minimum: int) -> list:
    order = sorted(photos, key=lambda k: (-len(photos[k]), k))
    return [k for k in order if len(photos[k]) >= minimum] or order[:FALLBACK]


def choose(pool, repeats: int) -> None:
    half = (TUNING,)
    settings = [Setting(c, g, o) for c in CONFIRM for g in GAIN for o in OOD]
    keys = [(s, st, f) for s in settings for st in SETS for f in FARMERS]
    table = dict(zip(keys, run_counts(pool, [(Variant(s), st, f, half, repeats) for s, st, f in keys])))
    out = {"split_seed": SPLIT_SEED, "farmer_seed": SEED, "repeats": repeats, "threshold": {}}
    for name, cap in (("with_cap", ESC_CAP), ("no_cap", None)):
        p = pick(table, settings, DEFAULT_SETTING, cap, Setting.distance)
        out["threshold"][name] = {**p, "chosen": vars(p["chosen"]), "best": vars(p["best"])}

    classes, pairs = defaultdict(set), defaultdict(set)
    for st in SETS:
        for r in simulate(Variant(), st, "honest", half, 1):
            if wrong0(r):
                classes[r.final_disease].add(source_photo(r.image_id))
            if r.cnn_top1 != r.true_class:
                pairs[tuple(sorted((r.cnn_top1, r.true_class)))].add(source_photo(r.image_id))
    out["class_photos"] = {k: len(v) for k, v in sorted(classes.items(), key=lambda kv: (-len(kv[1]), kv[0]))}
    out["pair_photos"] = {"+".join(k): len(v) for k, v in sorted(pairs.items(), key=lambda kv: (-len(kv[1]), kv[0]))}
    cls = top_or_min(classes, MIN_CLASS_PHOTOS)
    out["classes"], out["pairs"] = cls, [list(p) for p in top_or_min(pairs, MIN_PAIR_PHOTOS)]

    opts = [0.85, *CLASS_THRESHOLDS]
    keys_a = [(t, st, f) for t in opts for st in SETS for f in FARMERS]
    ta = dict(zip(keys_a, run_counts(pool, [
        (Variant(by_class=tuple((c, t) for c in cls)), st, f, half, repeats) for t, st, f in keys_a])))
    out["class_threshold"] = {name: pick(ta, opts, 0.85, cap, lambda t: t)
                              for name, cap in (("with_cap", ESC_CAP), ("no_cap", None))}
    out["class_threshold_tuning"] = [{"threshold": t, "set": st, "farmer": f, **c} for (t, st, f), c in ta.items()]
    out["sweep_tuning"] = [{**vars(s), "set": st, "farmer": f, **c} for (s, st, f), c in table.items()]
    (OUT / "c5_choices.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if not k.endswith("_tuning")}, indent=1))


# ---------------------------------------------------------------- hold-out half
def variants(ch: dict) -> dict[str, Variant]:
    pairs = tuple(map(tuple, ch["pairs"]))
    ta = ch["class_threshold"]["with_cap"]["chosen"]
    out = {"baseline": Variant(), "option_a": Variant(by_class=tuple((c, ta) for c in ch["classes"])),
           "option_b": Variant(pairs=pairs)}
    for name in ("with_cap", "no_cap"):
        s = Setting(**ch["threshold"][name]["chosen"])
        out[f"threshold_{name}"] = Variant(s)
        out[f"threshold_{name}+b"] = Variant(s, pairs=pairs)
    return out


def evaluate(pool, repeats: int) -> None:
    ch = json.loads((OUT / "c5_choices.json").read_text("utf-8"))
    settings = [Setting(c, g, o) for c in CONFIRM for g in GAIN for o in OOD]
    keys = [(s, st, f) for s in settings for st in SETS for f in FARMERS]
    done = run_counts(pool, [(Variant(s), st, f, (HOLDOUT,), repeats) for s, st, f in keys])
    hold = [{**vars(s), "set": st, "farmer": f, **c} for (s, st, f), c in zip(keys, done)]
    with (OUT / "c5_sweep.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, ["half", *hold[0]])
        w.writeheader()
        for h, part in ((TUNING, ch["sweep_tuning"]), (HOLDOUT, hold)):
            w.writerows({"half": h, **r} for r in part)

    vs = variants(ch)
    keys_v = [(n, st, f) for n in vs for st in SETS for f in FARMERS]
    res = dict(zip(keys_v, run_results(pool, [(vs[n], st, f, (HOLDOUT,), repeats) for n, st, f in keys_v])))
    out = {"repeats": repeats, "variants": []}
    for (n, st, f), rs in res.items():
        base = {r.image_id for r in res["baseline", st, f] if wrong0(r)}
        fate = [r for r in rs if r.image_id in base]
        out["variants"].append({"variant": n, "set": st, "farmer": f, **counts(rs), "fate": {
            "images": len(base), "runs": len(fate), "still_wrong": sum(map(wrong, fate)),
            "now_right": sum(map(right, fate)), "escalated": sum(r.decision == "escalate" for r in fate)}})

    repo, rows, half = _data()
    probs = {(st, r.image_id): r.probs for st in SETS for r in rows[st]}
    listed = [(st, half[source_photo(r.image_id)], r) for st in SETS
              for r in simulate(Variant(), st, "honest", (TUNING, HOLDOUT), 1) if wrong0(r)]
    with (OUT / "c5_confident_wrong.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["set", "half", "image_id", "source_photo", "true_class", "cnn_class", "cnn_probability",
                    "confirmed_class", "engine_probability"])
        for st, h, r in sorted(listed, key=lambda x: (x[0], x[2].true_class, x[2].cnn_top1, x[2].image_id)):
            w.writerow([st, h, r.image_id, source_photo(r.image_id), r.true_class, r.cnn_top1,
                        f"{probs[st, r.image_id][r.cnn_top1]:.4f}", r.final_disease, f"{r.final_top_prob:.4f}"])
    n = Counter((st, h) for st, h, _ in listed)
    out["confident_wrong"] = {f"{st}/{h}": n[st, h] for st in SETS for h in (TUNING, HOLDOUT)}
    out["below_ood"] = {f"{st}/{h}": {str(o): sum(max(r.probs.values()) < o for r in rows[st]
                                                 if half[source_photo(r.image_id)] == h) for o in OOD}
                        for st in SETS for h in (TUNING, HOLDOUT)}
    (OUT / "c5_results.json").write_text(json.dumps(out, indent=1), encoding="utf-8")


# ---------------------------------------------------------------- questions
def ask_stats(res: list[CaseResult], qs: list[str]) -> dict:
    out = {q: {"asks": 0, "gain": 0.0, "before": 0, "after": 0, "photos": set(), "lost": Counter()} for q in qs}
    for r in res:
        path = r.top1_path.split(";")
        for i, (q, g) in enumerate(zip(r.question_ids.split(";"), r.info_gains.split(";"))):
            if not q:
                continue
            s, b, a = out[q], path[i] == r.true_class, path[i + 1] == r.true_class
            s["asks"] += 1
            s["gain"] += float(g)
            s["before"] += b
            s["after"] += a
            s["photos"].add(source_photo(r.image_id))
            if b and not a:
                s["lost"][f"{r.true_class} -> {path[i + 1]}"] += 1
    return {q: {**s, "photos": len(s["photos"])} for q, s in out.items()}


PATHS = (("clean", False), ("hard", False), ("clean", True))  # set, symptom-only


def question_shard(args) -> tuple[dict, dict]:
    """Counts for one share of the photos (added up over shards by ``questions``)."""
    new, repeats, shard = args
    use_cache()
    repo, _, half = _data()
    repo.hidden = ""  # a worker keeps its repo between shards
    qs, both, stats, without = sorted(repo.questions()), (TUNING, HOLDOUT), {}, {}
    for st, so in PATHS:
        name = "symptom_only" if so else st
        base = simulate(Variant(symptom_only=so), st, "honest", both, repeats, shard)
        later = simulate(Variant(new, symptom_only=so), st, "honest", both, repeats, shard)
        for at, res in (("0.85", base), ("new", later)):
            stats.update({(at, name, q): x for q, x in ask_stats(res, qs).items()})
        for q in qs:  # the same cases (image, repeat) with the question and with it left out
            asked = {(r.image_id, r.repeat): r for r in base if q in r.question_ids.split(";")}
            rest = {} if not asked else {
                (r.image_id, r.repeat): r
                for r in simulate(Variant(without=q, symptom_only=so), st, "honest", both, repeats, shard)
                if (r.image_id, r.repeat) in asked}
            for h in both:
                ks = [k for k in asked if half[source_photo(k[0])] == h]
                without[q, name, h] = {
                    "runs": len(ks), "photos": len({source_photo(k[0]) for k in ks}),
                    "right_with": sum(right(asked[k]) for k in ks), "right_without": sum(right(rest[k]) for k in ks),
                    "wrong_with": sum(wrong(asked[k]) for k in ks), "wrong_without": sum(wrong(rest[k]) for k in ks)}
    return stats, without


def questions(pool, repeats: int) -> None:
    ch = json.loads((OUT / "c5_choices.json").read_text("utf-8"))
    new = Setting(**ch["threshold"]["with_cap"]["chosen"])
    parts = list(pool.map(question_shard, [(new, repeats, i) for i in range(SHARDS)]))

    def total(which: int, key) -> dict:
        ds = [p[which][key] for p in parts]
        return {k: sum((d[k] for d in ds), Counter()) if k == "lost" else sum(d[k] for d in ds) for k in ds[0]}
    out = {"repeats": repeats, "farmer": "honest", "new_threshold": new.confirm,
           "stats": [{"at": k[0], "path": k[1], "question": k[2], **total(0, k)} for k in parts[0][0]],
           "without": [{"question": k[0], "path": k[1], "half": k[2], **total(1, k)} for k in parts[0][1]]}
    for s in out["stats"]:
        s["lost"] = s["lost"].most_common(3)
    (OUT / "c5_questions.json").write_text(json.dumps(out, indent=1), encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("step", choices=["choose", "evaluate", "questions"])
    ap.add_argument("--repeats", type=int, default=20)
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    with ProcessPoolExecutor(a.workers) as pool:
        {"choose": choose, "evaluate": evaluate, "questions": questions}[a.step](pool, a.repeats)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
