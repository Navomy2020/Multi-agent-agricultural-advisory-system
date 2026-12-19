"""C4 simulation harness: farmers, determinism, question budget, decisions."""

from __future__ import annotations

import random
from collections import Counter
from pathlib import Path

import pytest
from engine_interface import EngineConfig

from engine.knowledge import NOT_SURE, InMemoryKnowledgeRepo
from engine.sim.farmer import (
    HonestFarmer,
    MistakenFarmer,
    UnsureFarmer,
    honest_distribution,
    make_farmer,
)
from engine.sim.full_run import question_stats, target_met
from engine.sim.harness import (
    PANICLE_CLASS,
    PANICLE_STAGES,
    CaseResult,
    SimRow,
    assign_stages,
    context_for,
    load_rows,
    run,
    sample_rows,
)
from engine.sim.metrics import summarise

ROOT = Path(__file__).resolve().parents[2]
TOY = InMemoryKnowledgeRepo(Path(__file__).parent / "fixtures" / "toy_likelihoods.csv")
REAL = InMemoryKnowledgeRepo(ROOT / "knowledge" / "likelihoods.csv")
IDS = sorted(TOY.diseases())
CFG = EngineConfig()


def make_rows() -> list[SimRow]:
    """Synthetic CNN outputs: confident, ambiguous pairs and near-flat, over every class."""
    rows = []
    for i, d in enumerate(IDS):
        other = IDS[(i + 1) % len(IDS)]
        for kind, (pd, po) in {"conf": (0.95, 0.03), "amb": (0.48, 0.44), "flat": (0.3, 0.25)}.items():
            rest = (1 - pd - po) / (len(IDS) - 2)
            p = {x: rest for x in IDS}
            p[d], p[other] = pd, po
            rows.append(SimRow(f"{d}_{kind}", d, p))
    return assign_stages(rows, seed=1)


ROWS = make_rows()
FARMERS = [HonestFarmer(), UnsureFarmer(x=0.3), MistakenFarmer(y=0.2)]


# ---- farmers -----------------------------------------------------------------
def test_honest_farmer_matches_table_frequencies() -> None:
    rng = random.Random(0)
    n = 20000
    farmer = HonestFarmer()
    for d in ("tungro", "blast"):
        for q in TOY.questions():
            counts = Counter(farmer.answer(d, q, TOY, rng) for _ in range(n))
            for o, p in honest_distribution(d, q, TOY).items():
                assert counts[o] / n == pytest.approx(p, abs=0.015), (d, q, o)


def test_honest_distribution_leaves_out_not_sure_and_sums_to_one() -> None:
    for q in REAL.questions():
        dist = honest_distribution("blast", q, REAL)
        assert NOT_SURE not in dist
        assert sum(dist.values()) == pytest.approx(1.0)


def test_unsure_farmer_says_not_sure_about_x_of_the_time() -> None:
    q = next(q for q in REAL.questions() if NOT_SURE in REAL.options(q))
    rng, n = random.Random(1), 20000
    share = sum(UnsureFarmer(x=0.3).answer("blast", q, REAL, rng) == NOT_SURE for _ in range(n)) / n
    assert share == pytest.approx(0.3, abs=0.015)


def test_mistaken_farmer_with_y_1_never_gives_the_honest_answer() -> None:
    q = TOY.questions()[0]
    a, b = random.Random(5), random.Random(5)
    for _ in range(500):
        wrong = MistakenFarmer(y=1.0).answer("tungro", q, TOY, a)
        right = HonestFarmer().answer("tungro", q, TOY, b)
        assert wrong != right and wrong != NOT_SURE


def test_y_0_and_x_0_behave_like_honest() -> None:
    for farmer in (UnsureFarmer(x=0.0), MistakenFarmer(y=0.0)):
        a, b = random.Random(9), random.Random(9)
        for q in REAL.questions():
            assert farmer.answer("hispa", q, REAL, a) == HonestFarmer().answer("hispa", q, REAL, b)


def test_make_farmer_rejects_unknown() -> None:
    with pytest.raises(ValueError):
        make_farmer("liar")


# ---- harness -----------------------------------------------------------------
@pytest.mark.parametrize("farmer", FARMERS, ids=lambda f: f.name)
def test_same_seed_gives_identical_results(farmer) -> None:
    assert run(ROWS, REAL, CFG, farmer, 3, seed=42) == run(ROWS, REAL, CFG, farmer, 3, seed=42)


def test_results_do_not_depend_on_other_rows() -> None:
    full = run(ROWS, REAL, CFG, HonestFarmer(), 2, seed=7)
    one = run(ROWS[4:5], REAL, CFG, HonestFarmer(), 2, seed=7)
    assert one == [r for r in full if r.image_id == ROWS[4].image_id]


@pytest.mark.parametrize("repo", [TOY, REAL], ids=["toy", "b_table"])
@pytest.mark.parametrize("farmer", FARMERS, ids=lambda f: f.name)
def test_every_case_ends_decided_within_three_questions(repo, farmer) -> None:
    results = run(ROWS, repo, CFG, farmer, 5, seed=3)
    assert len(results) == 5 * len(ROWS)
    for r in results:
        assert r.decision in ("confirm", "escalate")
        assert r.questions_asked <= CFG.max_questions
        assert (r.reason == "") == (r.decision == "confirm")
    assert any(r.questions_asked > 0 for r in results)  # the rows do reach questions


def test_stage_assignment_is_seeded_and_panicle_blight_has_heads() -> None:
    assert assign_stages(ROWS, 1) == ROWS
    assert all(r.stage in PANICLE_STAGES for r in ROWS if r.label == PANICLE_CLASS)
    many = assign_stages([SimRow(f"{i}", PANICLE_CLASS, {}) for i in range(50)], 2)
    assert {r.stage for r in many} == set(PANICLE_STAGES)


@pytest.mark.parametrize("stage", ["seedling", "vegetative", "reproductive", "ripening"])
def test_context_for_gives_that_stage(stage: str) -> None:
    context_for(stage)  # asserts internally


def test_load_rows_and_sample_from_preds_test() -> None:
    rows = load_rows(ROOT / "training" / "preds_test.csv", IDS)
    assert len(rows) > 1000
    assert all(abs(sum(r.probs.values()) - 1) < 1e-9 for r in rows[:50])
    s = sample_rows(rows, 50, seed=42)
    assert len(s) == 50 and s == sample_rows(rows, 50, seed=42)


def test_metrics_on_a_small_run() -> None:
    results = run(ROWS, REAL, CFG, HonestFarmer(), 2, seed=1)
    s = summarise(results)
    assert s.n == len(results) and 0 <= s.escalation_rate <= 1
    assert s.max_questions <= 3


# ---- Day 9: symptom-only path and the full-run tables ------------------------
def test_symptom_only_never_uses_the_cnn() -> None:
    rows = [r for r in ROWS if r.stage == "vegetative"]
    results = run(rows, REAL, CFG, HonestFarmer(), 1, seed=1, symptom_only=True)
    assert {r.mode for r in results} == {"symptom_only"} and {r.cnn_top1 for r in results} == {""}
    # Same start for every case of a stage, whatever the CNN said.
    assert len({r.question_ids.split(";")[0] for r in results}) == 1


@pytest.mark.parametrize("symptom_only", [False, True])
def test_path_and_gains_match_the_questions(symptom_only: bool) -> None:
    for r in run(ROWS, REAL, CFG, UnsureFarmer(), 2, seed=1, symptom_only=symptom_only):
        path = r.top1_path.split(";")
        gains = [float(g) for g in r.info_gains.split(";") if g]
        assert len(path) == r.questions_asked + 1 and len(gains) == r.questions_asked
        assert path[-1] == r.final_disease
        assert all(g >= CFG.min_info_gain_bits - 1e-6 for g in gains)
        for option, before, after in zip(r.answers.split(";"), path, path[1:]):
            assert option != NOT_SURE or before == after


def _case(true: str, cnn: str, path: str, questions: str = "") -> CaseResult:
    ids = path.split(";")
    n = len(ids) - 1
    return CaseResult("i", 0, true, "ripening", cnn, "image", "confirm", "", ids[-1], 0.9, n,
                      questions, ";".join(["x"] * n), ";".join(["0.5"] * n), path)


def test_question_stats_by_hand() -> None:
    cases = [
        _case("blast", "tungro", "tungro;blast", "q_a"),             # q_a fixes it
        _case("blast", "blast", "blast;tungro;blast", "q_b;q_a"),    # q_b breaks, q_a fixes
        _case("blast", "blast", "blast"),                            # no question
    ]
    stats = question_stats(cases, ["q_a", "q_b", "q_c"])
    assert (stats["q_a"].asked, stats["q_a"].before, stats["q_a"].after) == (2, 0.0, 1.0)
    assert (stats["q_b"].asked, stats["q_b"].before, stats["q_b"].after) == (1, 1.0, 0.0)
    assert stats["q_a"].mean_gain == 0.5 and stats["q_c"].asked == 0


def test_target_verdict_needs_ten_points() -> None:
    wrong, fixed = _case("blast", "tungro", "tungro"), _case("blast", "tungro", "tungro;blast", "q_a")
    right = _case("blast", "blast", "blast")
    assert target_met([right] * 9 + [fixed])  # 90% -> 100%: exactly +10
    assert not target_met([right] * 10 + [fixed])
    assert not target_met([right] * 5 + [wrong] * 5)
