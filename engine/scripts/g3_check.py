"""Day 15, Gate G3: check the engine in-process on 3 fixed cases, a sweep and the follow-up table.

ENGINE ONLY: no HTTP, no database, no photo.  The CNN output of each case is a row of
training/preds_test.csv, which already holds softmax(logits / T); T is never applied here.
The same 3 cases as curl commands for the real API: engine/docs/g3_check_for_navya.md.

(a) every question is allowed at the field's crop stage (stages read here from questions.csv);
(b) "not_sure" leaves the top-3 (and the whole belief) unchanged;
(c) the stop rules of ENGINE.md section 6 and 7, compared with a second, separate calculation;
(d) the follow-up rules of engine/docs/followup_rules.md, typed in again here as plain ifs.

Usage (from the repo root):  python -B engine/scripts/g3_check.py [--verbose]
Exit code 0 = no mismatch.
"""

from __future__ import annotations

import argparse
import csv
import math
import random
import sys
from collections import Counter
from datetime import date, timedelta
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import engine  # noqa: E402,F401  (puts docs/contracts on sys.path)
from engine_interface import Ask, CnnOutput, Confirm, Context, EngineConfig, FollowupInput  # noqa: E402

from engine.context import CONFIG_DIR, parse_simple_yaml  # noqa: E402
from engine.engine import KrishimitraEngine, field_stage  # noqa: E402
from engine.knowledge import InMemoryKnowledgeRepo  # noqa: E402

TODAY = date(2026, 12, 30)
SEED = 2026
LIVE = ROOT / "backend" / "app" / "engine_config.yaml"
PROVISIONAL = CONFIG_DIR / "recommended_thresholds.yaml"
NOT_SURE = "not_sure"
STAGE_DAYS = {"seedling": 10, "vegetative": 40, "reproductive": 70, "ripening": 110}

# name, photo in preds_test.csv, days after sowing, expected stage, answers
CASES = (
    ("1 unsure photo, seedlings, farmer always not sure", "107273.jpg", 10, "seedling", "not_sure"),
    ("2 unsure photo, grain stage, one not_sure then real answers", "107273.jpg", 70, "reproductive", "mixed"),
    ("3 confident photo", "102726.jpg", 40, "vegetative", "first"),
)

problems: list[str] = []
checks: Counter[str] = Counter()


def check(kind: str, ok: bool, text: str) -> None:
    checks[kind] += 1
    if not ok:
        problems.append(f"{kind}: {text}")


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def top3(belief: dict[str, float]) -> list[tuple[str, float]]:
    return sorted(belief.items(), key=lambda kv: (-kv[1], kv[0]))[:3]


def show(belief: dict[str, float]) -> str:
    return ", ".join(f"{d} {p:.4f}" for d, p in top3(belief))


def entropy(p: list[float]) -> float:
    return -math.fsum(x * math.log2(x) for x in p if x > 0)


def gain(repo, belief: dict[str, float], q: str) -> float:
    """Expected information gain in bits, written from ENGINE.md section 5 (no engine code)."""
    ds = sorted(belief)
    opts = [o for o in repo.options(q) if o != NOT_SURE]
    like = {d: [repo.likelihood(d, q, o) for o in opts] for d in ds}
    total = entropy([belief[d] for d in ds])
    for i in range(len(opts)):
        joint = [belief[d] * like[d][i] / math.fsum(like[d]) for d in ds]
        p = math.fsum(joint)
        if p > 0:
            total -= p * entropy([j / p for j in joint])
    return total


def expected_step(repo, step, cfg: EngineConfig, stage: str, stages: dict[str, set[str]]) -> tuple:
    """What ENGINE.md section 6 says must happen for this belief and history."""
    st = step.state
    best = max(st.posterior.values())
    if best >= cfg.confirm_threshold:
        return ("confirm", top3(st.posterior)[0][0])
    if len(st.answers) >= cfg.max_questions:
        return ("escalate", "low_confidence")
    done = {q for q, _ in st.answers}
    gains = {q: gain(repo, st.posterior, q) for q in repo.questions() if q not in done and stage in stages[q]}
    if not gains or max(gains.values()) < cfg.min_info_gain_bits:
        return ("escalate", "no_separating_question")
    return ("ask", {q for q, g in gains.items() if g >= max(gains.values()) - 1e-9})


def check_step(repo, step, cfg, stage, stages, where: str) -> None:
    want = expected_step(repo, step, cfg, stage, stages)
    if isinstance(step, Ask):
        got = ("ask", step.question_id)
        ok = want[0] == "ask" and step.question_id in want[1]
        check("(a) question allowed at crop stage", stage in stages[step.question_id],
              f"{where}: {step.question_id} asked at {stage}")
        check("(c) at most max_questions", step.question_number <= cfg.max_questions, where)
    else:
        got = ("confirm", step.disease_id) if isinstance(step, Confirm) else ("escalate", step.reason)
        ok = got == want
    check("(c) stop rule and question choice", ok, f"{where}: expected {want}, got {got}")


def probs_of(row: dict[str, str], ids: list[str]) -> dict[str, float]:
    raw = {d: float(row[f"p_{d}"]) for d in ids}
    total = math.fsum(raw.values())  # the CSV is rounded; the engine wants a sum of 1 +- 1e-6
    return {d: v / total for d, v in raw.items()}


def play(eng, repo, cfg, stages, probs, das: int, pick, where: str, log=None):
    """One case from start to decision; every step is checked."""
    ctx = Context(TODAY - timedelta(days=das), "mundakan", "Uma", TODAY)
    stage = field_stage(ctx)
    step = eng.start(CnnOutput(probs, False), ctx, repo, cfg)
    want_mode = "symptom_only" if max(probs.values()) < cfg.ood_max_prob else "image"
    check("(c) out-of-distribution rule", step.state.mode == want_mode,
          f"{where}: top {max(probs.values()):.4f}, mode {step.state.mode}")
    if log:
        log(f"start ({stage}): CNN {show(probs)}\n  belief {show(step.state.posterior)}")
    check_step(repo, step, cfg, stage, stages, where)
    while isinstance(step, Ask):
        q, before = step.question_id, step.state.posterior
        o = pick(q, len(step.state.answers), repo)
        step = eng.answer(step.state, q, o, repo, cfg, ctx=ctx)
        if o == NOT_SURE:
            check("(b) not_sure leaves the top-3 unchanged",
                  step.state.posterior == before and top3(step.state.posterior) == top3(before), f"{where}: {q}")
        if log:
            log(f"  Q{len(step.state.answers)} {q} -> {o}: belief {show(step.state.posterior)}")
        check_step(repo, step, cfg, stage, stages, where)
    if log:
        log(f"  => {'CONFIRM ' + step.disease_id + f' {step.posterior:.4f}' if isinstance(step, Confirm) else 'ESCALATE ' + step.reason}")
    return step


def first_option(q: str, _n: int, repo) -> str:
    return next(o for o in repo.options(q) if o != NOT_SURE)


PICKS = {
    "not_sure": lambda q, n, repo: NOT_SURE,
    "first": first_option,
    "mixed": lambda q, n, repo: NOT_SURE if n == 0 else first_option(q, n, repo),
}


def followup_by_hand(day: int, treated: bool, new: bool, spreading: bool, pct: int) -> tuple[str, str]:
    """The table in engine/docs/followup_rules.md.  50 is a project rule, not POP."""
    if not treated:
        return "NOT_TREATED", "REMIND"
    if spreading:
        return "WORSENING", "SWITCH_OR_ESCALATE"
    if pct >= 50:
        return ("WORSENING" if new else "STABLE"), "SWITCH_OR_ESCALATE"
    if new:
        return "STABLE", ("SWITCH_OR_ESCALATE" if day == 14 else "REPEAT")
    return "IMPROVING", "CONTINUE"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--verbose", action="store_true", help="list every mismatch, not only the first 20")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    repo = InMemoryKnowledgeRepo(ROOT / "knowledge" / "likelihoods.csv")
    stages = {r["id"]: {s.strip() for s in r["stages"].split(";") if s.strip()} or set(STAGE_DAYS)
              for r in read_csv(ROOT / "knowledge" / "questions.csv")}
    ids = sorted(repo.diseases())
    rows = read_csv(ROOT / "training" / "preds_test.csv")
    by_id = {r["image_id"]: r for r in rows}
    eng = KrishimitraEngine()
    print("ENGINE ONLY (in-process): nothing here went through the real API.\n")

    outcomes: dict[tuple[str, str], Counter] = {}
    for label, path in (("live", LIVE), ("provisional", PROVISIONAL)):
        cfg = EngineConfig(**parse_simple_yaml(path.read_text("utf-8")))
        print(f"##### {label} thresholds: {path.relative_to(ROOT).as_posix()}: confirm {cfg.confirm_threshold}, "
              f"max questions {cfg.max_questions}, gain {cfg.min_info_gain_bits}, low top probability {cfg.ood_max_prob}")
        for name, image, das, want_stage, how in CASES:
            print(f"\nCase {name} [{image}, {das} days after sowing]")
            check("case setup", field_stage(Context(TODAY - timedelta(days=das), "mundakan", "Uma", TODAY)) == want_stage, name)
            play(eng, repo, cfg, stages, probs_of(by_id[image], ids), das, PICKS[how], f"{label} case {name}", print)

        # Sweep: every test photo at every stage, once "always not sure" and once random answers.
        rng = random.Random(SEED)
        for how in ("not_sure", "random"):
            pick = PICKS["not_sure"] if how == "not_sure" else (lambda q, n, r: rng.choice(r.options(q)))
            tally = outcomes.setdefault((label, how), Counter())
            for r, (stage, das) in product(rows, STAGE_DAYS.items()):
                end = play(eng, repo, cfg, stages, probs_of(r, ids), das, pick, f"{label} sweep {r['image_id']} {stage} {how}")
                tally["confirm" if isinstance(end, Confirm) else end.reason, len(end.state.answers)] += 1

        # The edge of the low-top-probability rule: exactly at the limit is still a usable photo.
        for p, mode in ((cfg.ood_max_prob, "image"), (cfg.ood_max_prob - 1e-4, "symptom_only")):
            edge = {d: (1 - p) / (len(ids) - 1) for d in ids} | {"blast": p}
            end = play(eng, repo, cfg, stages, edge, 40, PICKS["not_sure"], f"{label} edge {p}")
            check("(c) out-of-distribution rule", end.state.mode == mode, f"{label}: top {p} -> {end.state.mode}")
        print()

    for day, t, n, s, pct in product((7, 14), (True, False), (True, False), (True, False), range(101)):
        r = eng.followup(FollowupInput(day, t, n, s, pct), EngineConfig())
        want = followup_by_hand(day, t, n, s, pct)
        check("(d) follow-up table", (r.status, r.action) == want,
              f"day={day} treated={t} new={n} spreading={s} pct={pct}: expected {want}, got {(r.status, r.action)}")

    print("##### Sweep: 1514 test photos x 4 crop stages; simulated answers, so these are rule checks, not field results")
    for (label, how), tally in outcomes.items():
        print(f"{label}, answers {how}: " + "; ".join(f"{k[0]} after {k[1]} questions: {v}" for k, v in sorted(tally.items())))
    for label in ("live", "provisional"):
        seen = {k[0] for (lab, _), t in outcomes.items() if lab == label for k in t}
        print(f"stop rules that fired in the {label} sweep: {sorted(seen)}")
    print("\n##### Checks")
    for kind, count in sorted(checks.items()):
        bad = sum(p.startswith(kind) for p in problems)
        print(f"{kind}: {count} checked, {bad} mismatches")
    for p in problems if a.verbose else problems[:20]:
        print("MISMATCH", p)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
