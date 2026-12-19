"""C3 part 2 tests: belief update, not_sure, stop rules and their order, errors.

Toy table (engine/tests/fixtures/toy_likelihoods.csv, not agronomy) and B's table.
The contract tests in docs/contracts/test_engine_contract.py also run against
KrishimitraEngine, including every test marked real_engine.
"""

from __future__ import annotations

import copy
import math
from datetime import date
from pathlib import Path

import pytest
from engine_interface import (
    Ask,
    CaseAlreadyDecided,
    CnnOutput,
    Confirm,
    Context,
    EngineConfig,
    EngineState,
    Escalate,
    InvalidOption,
    QuestionAlreadyAnswered,
    UnknownQuestion,
)

from engine.engine import ENGINE_VERSION, KrishimitraEngine, load_engine_config, update
from engine.knowledge import NOT_SURE, InMemoryKnowledgeRepo

ROOT = Path(__file__).resolve().parents[2]
TOY = InMemoryKnowledgeRepo(Path(__file__).parent / "fixtures" / "toy_likelihoods.csv")
REAL = InMemoryKnowledgeRepo(ROOT / "knowledge" / "likelihoods.csv")
IDS = sorted(TOY.diseases())
CTX = Context(date(2026, 6, 15), "virippu", None, date(2026, 7, 20))
ENG = KrishimitraEngine()
# Never confirms, never stops for low gain: runs until max_questions.
NEVER_STOP = EngineConfig(confirm_threshold=1.01, min_info_gain_bits=-1.0)


def probs(**top: float) -> dict[str, float]:
    """CNN output: the given classes, the rest share what is left equally."""
    rest = (1 - sum(top.values())) / (len(IDS) - len(top))
    return {d: top.get(d, rest) for d in IDS}


def open_state(post: dict[str, float], pending: str | None = None) -> EngineState:
    asked = (pending,) if pending else ()
    return EngineState(dict(post), asked, (), "image", ENGINE_VERSION)


def flat() -> dict[str, float]:
    return {d: 1 / len(IDS) for d in IDS}


# ---- belief update -------------------------------------------------------------
def test_update_is_bayes_rule() -> None:
    old = probs(tungro=0.4, blast=0.3)
    new = update(old, "q_toy_one", "opt_a", TOY, 1e-6)
    raw = {d: old[d] * TOY.likelihood(d, "q_toy_one", "opt_a") for d in IDS}
    total = math.fsum(raw.values())
    for d in IDS:
        assert new[d] == pytest.approx(raw[d] / total, rel=1e-12)
    assert math.fsum(new.values()) == pytest.approx(1.0, abs=1e-12)


def test_update_survives_tiny_probabilities() -> None:
    old = {d: 1e-300 for d in IDS}
    old["tungro"] = 1 - 1e-300 * (len(IDS) - 1)
    new = update(old, "q_toy_one", "opt_b", TOY, 1e-6)
    assert all(math.isfinite(v) and v >= 0 for v in new.values())
    assert math.fsum(new.values()) == pytest.approx(1.0)


class ZeroRepo:
    """A repo that wrongly returns 0: the floor must stop it from eliminating a disease."""

    def __init__(self) -> None:
        self.questions, self.options = TOY.questions, TOY.options

    def likelihood(self, d: str, q: str, o: str) -> float:
        return 0.0 if d == "tungro" else TOY.likelihood(d, q, o)


def test_likelihood_floor_keeps_every_disease_alive() -> None:
    new = update(flat(), "q_toy_one", "opt_a", ZeroRepo(), 1e-6)
    assert new["tungro"] > 0


def test_answer_moves_belief_toward_the_answers_disease() -> None:
    ask = ENG.start(CnnOutput(probs(tungro=0.45, blast=0.45), False), CTX, TOY, NEVER_STOP)
    assert isinstance(ask, Ask)
    q = ask.question_id
    best_for_tungro = max(TOY.options(q), key=lambda o: TOY.likelihood("tungro", q, o))
    nxt = ENG.answer(ask.state, q, best_for_tungro, TOY, NEVER_STOP)
    assert nxt.state.posterior["tungro"] > ask.state.posterior["tungro"]


# ---- not_sure ------------------------------------------------------------------
@pytest.mark.parametrize("repo", [TOY, REAL], ids=["toy", "b_table"])
def test_not_sure_has_the_same_likelihood_for_every_disease(repo) -> None:
    for q in repo.questions():
        if NOT_SURE in repo.options(q):
            values = {repo.likelihood(d, q, NOT_SURE) for d in repo.diseases()}
            assert len(values) == 1, q


@pytest.mark.parametrize("repo", [TOY, REAL], ids=["toy", "b_table"])
def test_not_sure_does_not_change_the_belief(repo) -> None:
    post = probs(tungro=0.37, blast=0.21, hispa=0.2)
    for q in repo.questions():
        if NOT_SURE not in repo.options(q):
            continue
        nxt = ENG.answer(open_state(post, q), q, NOT_SURE, repo, NEVER_STOP)
        assert nxt.state.posterior == post  # exactly, not approximately
        assert nxt.state.answers == ((q, NOT_SURE),)


def test_not_sure_is_skipped_even_if_its_stored_value_is_biased() -> None:
    """Day 9: normalised like a real option, not_sure was ~0.55 for normal and ~0.19
    for blast.  For every class and question of B's table the belief must not move."""

    class Biased:
        def __getattr__(self, name):
            return getattr(REAL, name)

        def likelihood(self, d, q, o):
            if o == NOT_SURE:
                return 0.55 if d == "normal" else 0.19
            return REAL.likelihood(d, q, o)

    for q in REAL.questions():
        for top in IDS:
            post = probs(**{top: 0.4})
            nxt = ENG.answer(open_state(post, q), q, NOT_SURE, Biased(), NEVER_STOP)
            for d in IDS:
                assert nxt.state.posterior[d] == post[d], (q, top, d)


def test_not_sure_flag_default_is_counts() -> None:
    assert load_engine_config()["not_sure_counts_as_question"] is True
    assert KrishimitraEngine().not_sure_counts_as_question is True


def run_all_not_sure(eng: KrishimitraEngine, cfg: EngineConfig) -> list:
    step = eng.start_symptom_only(CTX, TOY, cfg)
    steps = [step]
    while isinstance(step, Ask):
        step = eng.answer(step.state, step.question_id, NOT_SURE, TOY, cfg)
        steps.append(step)
    return steps


def test_not_sure_counts_toward_max_questions_when_flag_on() -> None:
    cfg = EngineConfig(confirm_threshold=1.01, min_info_gain_bits=-1.0, max_questions=2)
    steps = run_all_not_sure(KrishimitraEngine(not_sure_counts_as_question=True), cfg)
    assert sum(isinstance(s, Ask) for s in steps) == 2
    assert isinstance(steps[-1], Escalate) and steps[-1].reason == "low_confidence"


def test_not_sure_does_not_count_when_flag_off() -> None:
    cfg = EngineConfig(confirm_threshold=1.01, min_info_gain_bits=-1.0, max_questions=2)
    steps = run_all_not_sure(KrishimitraEngine(not_sure_counts_as_question=False), cfg)
    # Every toy question gets asked; the case ends because none is left.
    assert sum(isinstance(s, Ask) for s in steps) == len(TOY.questions())
    assert isinstance(steps[-1], Escalate) and steps[-1].reason == "no_separating_question"


def test_flag_off_still_counts_real_answers() -> None:
    eng = KrishimitraEngine(not_sure_counts_as_question=False)
    cfg = EngineConfig(confirm_threshold=1.01, min_info_gain_bits=-1.0, max_questions=1)
    ask = eng.start_symptom_only(CTX, TOY, cfg)
    nxt = eng.answer(ask.state, ask.question_id, NOT_SURE, TOY, cfg)
    assert isinstance(nxt, Ask)  # not_sure did not use the one question
    last = eng.answer(nxt.state, nxt.question_id, TOY.options(nxt.question_id)[0], TOY, cfg)
    assert isinstance(last, Escalate) and last.reason == "low_confidence"


# ---- stop rules: each one, at start --------------------------------------------
def test_start_cnn_alone_confirms_with_zero_questions() -> None:
    step = ENG.start(CnnOutput(probs(blast=0.97), False), CTX, TOY, EngineConfig())
    assert isinstance(step, Confirm) and step.disease_id == "blast"
    assert step.state.asked == () and step.state.status == "confirmed"


def test_rule_a_threshold_is_inclusive() -> None:
    post = probs(blast=0.7)
    cfg = EngineConfig(confirm_threshold=post["blast"])
    step = ENG.answer(open_state(post, "q_toy_two"), "q_toy_two", NOT_SURE, TOY, cfg)
    assert isinstance(step, Confirm) and step.disease_id == "blast"


def test_rule_b_escalates_low_confidence() -> None:
    step = ENG.start(CnnOutput(probs(tungro=0.45, blast=0.45), False), CTX, TOY,
                     EngineConfig(max_questions=0))
    assert isinstance(step, Escalate) and step.reason == "low_confidence"


def test_rule_c_escalates_no_separating_question() -> None:
    step = ENG.start(CnnOutput(probs(tungro=0.45, blast=0.45), False), CTX, TOY,
                     EngineConfig(min_info_gain_bits=100.0))
    assert isinstance(step, Escalate) and step.reason == "no_separating_question"


def test_rule_c_when_every_question_was_asked() -> None:
    cfg = EngineConfig(confirm_threshold=1.01, min_info_gain_bits=-1.0, max_questions=99)
    step = ENG.start_symptom_only(CTX, TOY, cfg)
    while isinstance(step, Ask):
        step = ENG.answer(step.state, step.question_id, TOY.options(step.question_id)[0], TOY, cfg)
    assert isinstance(step, Escalate) and step.reason == "no_separating_question"
    assert len(step.state.answers) == len(TOY.questions())


def test_rule_d_asks_the_best_question() -> None:
    step = ENG.start(CnnOutput(probs(tungro=0.45, blast=0.45), False), CTX, TOY, EngineConfig())
    assert isinstance(step, Ask) and step.question_number == 1
    assert step.state.asked == (step.question_id,) and step.state.status == "open"


# ---- stop rules: order, after an answer ----------------------------------------
# One answered state; each config makes several rules true at once.
POST = probs(tungro=0.5, blast=0.4)
Q = "q_toy_two"


def after_answer(cfg: EngineConfig):
    return ENG.answer(open_state(POST, Q), Q, NOT_SURE, TOY, cfg)  # belief unchanged


@pytest.mark.parametrize("cfg, expected", [
    # a beats b and c
    (EngineConfig(confirm_threshold=0.5, max_questions=1, min_info_gain_bits=100.0), "confirm"),
    # b beats c
    (EngineConfig(confirm_threshold=0.9, max_questions=1, min_info_gain_bits=100.0), "low_confidence"),
    # c beats d
    (EngineConfig(confirm_threshold=0.9, max_questions=3, min_info_gain_bits=100.0),
     "no_separating_question"),
    # nothing fires: d
    (EngineConfig(confirm_threshold=0.9, max_questions=3, min_info_gain_bits=0.0), "ask"),
], ids=["a_over_b_and_c", "b_over_c", "c_over_d", "d"])
def test_stop_rule_order_after_an_answer(cfg: EngineConfig, expected: str) -> None:
    step = after_answer(cfg)
    got = {Confirm: "confirm", Ask: "ask"}.get(type(step)) or step.reason
    assert got == expected


def test_confirm_after_an_answer() -> None:
    cfg = EngineConfig(confirm_threshold=0.6)
    post = probs(tungro=0.5, blast=0.45)
    step = ENG.answer(open_state(post, "q_toy_three"), "q_toy_three", "opt_c", TOY, cfg)
    assert isinstance(step, Confirm) and step.disease_id == "tungro"
    assert step.posterior == step.state.posterior["tungro"] >= 0.6


# ---- errors --------------------------------------------------------------------
def decided(kind: str) -> EngineState:
    if kind == "confirmed":
        step = ENG.start(CnnOutput(probs(blast=0.97), False), CTX, TOY, EngineConfig())
    else:
        step = ENG.start(CnnOutput(probs(tungro=0.45, blast=0.45), False), CTX, TOY,
                         EngineConfig(max_questions=0))
    assert step.state.status == kind
    return step.state


@pytest.mark.parametrize("kind", ["confirmed", "escalated"])
def test_answer_after_decision_raises_case_already_decided(kind: str) -> None:
    with pytest.raises(CaseAlreadyDecided):
        ENG.answer(decided(kind), "q_toy_one", "opt_a", TOY, EngineConfig())
    with pytest.raises(CaseAlreadyDecided):  # before every other check
        ENG.answer(decided(kind), "nope", "nope", TOY, EngineConfig())


def test_unknown_and_not_pending_question_raise_unknown_question() -> None:
    state = open_state(flat(), "q_toy_one")
    with pytest.raises(UnknownQuestion):
        ENG.answer(state, "q_nope", "opt_a", TOY, NEVER_STOP)
    with pytest.raises(UnknownQuestion):
        ENG.answer(state, "q_toy_two", "opt_a", TOY, NEVER_STOP)
    with pytest.raises(UnknownQuestion):  # nothing pending
        ENG.answer(open_state(flat()), "q_toy_one", "opt_a", TOY, NEVER_STOP)


def test_invalid_option_raises() -> None:
    with pytest.raises(InvalidOption):
        ENG.answer(open_state(flat(), "q_toy_two"), "q_toy_two", "opt_c", TOY, NEVER_STOP)


def test_same_question_twice_raises_already_answered() -> None:
    first = ENG.start_symptom_only(CTX, TOY, NEVER_STOP)
    second = ENG.answer(first.state, first.question_id, "opt_a", TOY, NEVER_STOP)
    with pytest.raises(QuestionAlreadyAnswered):
        ENG.answer(second.state, first.question_id, "opt_a", TOY, NEVER_STOP)


def test_answer_never_mutates_its_input() -> None:
    state = open_state(probs(tungro=0.5), "q_toy_one")
    before = copy.deepcopy(state)
    ENG.answer(state, "q_toy_one", "opt_a", TOY, NEVER_STOP)
    with pytest.raises(InvalidOption):
        ENG.answer(state, "q_toy_one", "bad", TOY, NEVER_STOP)
    assert state == before


# ---- end to end on B's table ---------------------------------------------------
def test_full_case_on_b_table_never_exceeds_three_questions() -> None:
    cfg = EngineConfig()
    for a, b in [("tungro", "blast"), ("downy_mildew", "brown_spot"), ("normal", "tungro")]:
        step = ENG.start(CnnOutput(probs(**{a: 0.45, b: 0.45}), False), CTX, REAL, cfg)
        n = 0
        while isinstance(step, Ask):
            q = step.question_id
            opt = max(REAL.options(q), key=lambda o: REAL.likelihood(a, q, o))
            step = ENG.answer(step.state, q, opt, REAL, cfg)
            n += 1
        assert n <= 3 and isinstance(step, (Confirm, Escalate))
        assert EngineState.from_json(step.state.to_json()) == step.state
