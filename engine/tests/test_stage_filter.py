"""G45: questions are asked only at the crop stages listed for them (Day 8).

The engine's update, stop rules and errors are tested in test_engine.py and in
docs/contracts/test_engine_contract.py.
"""

from __future__ import annotations

from datetime import date, timedelta
from itertools import combinations
from pathlib import Path

import pytest
from engine_interface import Ask, CnnOutput, Context, EngineConfig, EngineState

from engine.engine import KrishimitraEngine, field_stage
from engine.knowledge import InMemoryKnowledgeRepo
from engine.question_select import next_question

ROOT = Path(__file__).resolve().parents[2]
REAL = InMemoryKnowledgeRepo(ROOT / "knowledge" / "likelihoods.csv")
IDS = sorted(REAL.diseases())
PANICLE_QS = {q for q in REAL.questions() if "seedling" not in REAL.question_stages(q)
              and "vegetative" not in REAL.question_stages(q)}
CFG = EngineConfig()
TODAY = date(2026, 7, 1)
DAS = {"seedling": 10, "vegetative": 40, "reproductive": 70, "ripening": 110}


def ctx_at(stage: str) -> Context:
    ctx = Context(TODAY - timedelta(days=DAS[stage]), "virippu", None, TODAY)
    assert field_stage(ctx) == stage
    return ctx


def tie(a: str, b: str) -> dict[str, float]:
    small = 1e-4
    p = {d: small for d in IDS}
    p[a] = p[b] = (1 - small * (len(IDS) - 2)) / 2
    return p


def test_panicle_questions_exist_in_b_table() -> None:
    assert {"q_head_look", "q_grain_look", "q_husk_colour"} <= PANICLE_QS


@pytest.mark.parametrize("stage", ["seedling", "vegetative"])
def test_panicle_question_never_chosen_before_heading(stage: str) -> None:
    for a, b in combinations(IDS, 2):
        state = EngineState(tie(a, b), (), (), "image", "t")
        best = next_question(state, REAL, CFG, stage)
        assert best is not None and best[0] not in PANICLE_QS, (a, b, best)
        assert stage in REAL.question_stages(best[0])


@pytest.mark.parametrize("stage", ["reproductive", "ripening"])
def test_panicle_question_can_be_chosen_after_heading(stage: str) -> None:
    state = EngineState(tie("bacterial_panicle_blight", "normal"), (), (), "image", "t")
    best = next_question(state, REAL, CFG, stage)
    assert best is not None and best[0] in PANICLE_QS


def test_no_stage_means_no_filter() -> None:
    state = EngineState(tie("bacterial_panicle_blight", "normal"), (), (), "image", "t")
    assert next_question(state, REAL, CFG, None) == next_question(state, REAL, CFG, "reproductive")


def test_repo_without_question_stages_allows_every_question() -> None:
    toy = InMemoryKnowledgeRepo(Path(__file__).parent / "fixtures" / "toy_likelihoods.csv")
    assert all(len(toy.question_stages(q)) == 4 for q in toy.questions())


@pytest.mark.parametrize("stage", ["seedling", "vegetative"])
def test_engine_never_asks_panicle_question_before_heading(stage: str) -> None:
    """Whole cases through start/answer: every question asked must fit the stage."""
    eng, ctx = KrishimitraEngine(), ctx_at(stage)
    cfg = EngineConfig(confirm_threshold=1.01, min_info_gain_bits=-1.0)
    for a, b in combinations(IDS, 2):
        step = eng.start(CnnOutput(tie(a, b), ood=False), ctx, REAL, cfg)
        while isinstance(step, Ask):
            assert step.question_id not in PANICLE_QS, (a, b, step.question_id)
            opt = REAL.options(step.question_id)[0]
            step = eng.answer(step.state, step.question_id, opt, REAL, cfg, ctx=ctx)


def test_engine_can_ask_panicle_question_at_reproductive() -> None:
    eng = KrishimitraEngine()
    cnn = CnnOutput(tie("bacterial_panicle_blight", "normal"), ood=False)
    step = eng.start(cnn, ctx_at("reproductive"), REAL, CFG)
    assert isinstance(step, Ask) and step.question_id in PANICLE_QS


def test_answer_without_ctx_still_follows_the_contract() -> None:
    eng, cfg = KrishimitraEngine(), EngineConfig(confirm_threshold=1.01)
    step = eng.start(CnnOutput(tie("blast", "tungro"), ood=False), ctx_at("vegetative"), REAL, cfg)
    assert isinstance(step, Ask)
    nxt = eng.answer(step.state, step.question_id, REAL.options(step.question_id)[0], REAL, cfg)
    assert nxt.state.answers == ((step.question_id, REAL.options(step.question_id)[0]),)


# ---- own small questions file, so these do not depend on B's stages -------------
FIXTURES = Path(__file__).parent / "fixtures"
STAGED = InMemoryKnowledgeRepo(FIXTURES / "toy_likelihoods.csv", FIXTURES / "stage_questions.csv")


@pytest.mark.parametrize(
    "stage, banned",
    [("seedling", {"q_toy_two"}), ("vegetative", {"q_toy_two", "q_toy_three"}),
     ("reproductive", {"q_toy_three"}), ("ripening", {"q_toy_three"})],
)
def test_small_file_question_is_asked_only_at_its_stages(stage: str, banned: set[str]) -> None:
    asked: tuple[str, ...] = ()
    while best := next_question(EngineState(tie("tungro", "blast"), asked, (), "image", "t"),
                                STAGED, CFG, stage):
        asked += (best[0],)
    assert set(asked) == set(STAGED.questions()) - banned


def test_questions_file_without_a_stages_column_allows_every_stage(tmp_path: Path) -> None:
    f = tmp_path / "questions.csv"
    f.write_text("id,text_key\nq_toy_two,q.toy_two\n", encoding="utf-8")
    repo = InMemoryKnowledgeRepo(FIXTURES / "toy_likelihoods.csv", f)
    assert all(len(repo.question_stages(q)) == 4 for q in repo.questions())
