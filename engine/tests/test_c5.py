"""C5 tests: the two engine options (off = identical to before, on = as described) and the split."""

from __future__ import annotations

import csv
from datetime import date
from pathlib import Path

import pytest
from engine_interface import Ask, CnnOutput, Confirm, Context, EngineConfig, Escalate

from engine.engine import KrishimitraEngine, load_engine_config
from engine.knowledge import NOT_SURE, InMemoryKnowledgeRepo
from engine.sim.c5_baseline import BASELINE, HEAD, ROOT, load_sets, snapshot
from engine.sim.c5_split import HOLDOUT, TUNING, load_groups, source_photo

REAL = InMemoryKnowledgeRepo(ROOT / "knowledge" / "likelihoods.csv")
IDS = sorted(REAL.diseases())
CTX = Context(date(2026, 6, 15), "virippu", None, date(2026, 7, 20))
CFG = EngineConfig()
PAIR = [("blast", "tungro")]


def cnn(**top: float) -> CnnOutput:
    rest = (1 - sum(top.values())) / (len(IDS) - len(top))
    return CnnOutput({d: top.get(d, rest) for d in IDS}, ood=False)


SURE = cnn(blast=0.96, tungro=0.03)


# ---- options off ---------------------------------------------------------------
def test_options_are_off_in_the_config_file() -> None:
    cfg = load_engine_config()
    assert cfg["confirm_threshold_by_class"] == {}
    assert cfg["ask_first_pairs"] == []
    eng = KrishimitraEngine()
    assert not eng.confirm_threshold_by_class and not eng.ask_first_pairs


def test_options_off_match_the_snapshot_taken_before_the_change() -> None:
    """Every hold-out case, row by row: decision, reason, disease, probability, questions."""
    with BASELINE.open(newline="", encoding="utf-8") as f:
        before = list(csv.reader(f))
    assert before[0] == HEAD
    assert len(before) - 1 == 10284
    now = snapshot()
    assert len(now) == len(before) - 1
    changed = [(b, n) for b, n in zip(before[1:], now) if b != n]
    assert changed == []


# ---- (a) threshold for single classes ---------------------------------------------
def test_class_threshold_raises_only_that_class() -> None:
    eng = KrishimitraEngine(confirm_threshold_by_class={"blast": 0.99})
    assert isinstance(KrishimitraEngine().start(SURE, CTX, REAL, CFG), Confirm)
    assert not isinstance(eng.start(SURE, CTX, REAL, CFG), Confirm)
    other = cnn(hispa=0.96, tungro=0.03)
    assert eng.start(other, CTX, REAL, CFG) == KrishimitraEngine().start(other, CTX, REAL, CFG)


def test_class_threshold_cannot_lower_the_global_one() -> None:
    eng, unsure = KrishimitraEngine(confirm_threshold_by_class={"blast": 0.10}), cnn(blast=0.6, tungro=0.3)
    assert not isinstance(eng.start(unsure, CTX, REAL, CFG), Confirm)


# ---- (b) ask first for known pairs ------------------------------------------------
def test_pair_asks_one_question_even_above_the_threshold() -> None:
    eng = KrishimitraEngine(ask_first_pairs=PAIR)
    step = eng.start(SURE, CTX, REAL, CFG)
    assert isinstance(step, Ask) and step.question_number == 1
    # After that one question the normal rules are back: "not sure" leaves the belief alone.
    after = eng.answer(step.state, step.question_id, NOT_SURE, REAL, CFG, ctx=CTX)
    assert isinstance(after, Confirm) and after.disease_id == "blast"


def test_pair_asks_even_when_the_gain_is_below_the_minimum() -> None:
    cfg = EngineConfig(min_info_gain_bits=99.0)
    assert isinstance(KrishimitraEngine(ask_first_pairs=PAIR).start(SURE, CTX, REAL, cfg), Ask)


def test_other_pairs_and_symptom_only_are_not_touched() -> None:
    eng, plain, other = KrishimitraEngine(ask_first_pairs=PAIR), KrishimitraEngine(), cnn(hispa=0.96, tungro=0.03)
    assert isinstance(eng.start(other, CTX, REAL, CFG), Confirm)
    assert eng.start_symptom_only(CTX, REAL, CFG) == plain.start_symptom_only(CTX, REAL, CFG)


def test_pair_without_an_allowed_question_confirms_as_before() -> None:
    class NoQuestions(InMemoryKnowledgeRepo):
        def questions(self):
            return []

    repo = NoQuestions(ROOT / "knowledge" / "likelihoods.csv")
    assert isinstance(KrishimitraEngine(ask_first_pairs=PAIR).start(SURE, CTX, repo, CFG), Confirm)


@pytest.mark.parametrize("answer", [0, 1, -1])
def test_never_more_than_three_questions(answer: int) -> None:
    cfg = EngineConfig(confirm_threshold=1.01, min_info_gain_bits=-1.0)
    eng = KrishimitraEngine(ask_first_pairs=PAIR, confirm_threshold_by_class={"blast": 0.99})
    step, asked = eng.start(SURE, CTX, REAL, cfg), 0
    while isinstance(step, Ask):
        asked += 1
        assert asked <= 3
        option = list(REAL.options(step.question_id))[answer]
        step = eng.answer(step.state, step.question_id, option, REAL, cfg, ctx=CTX)
    assert isinstance(step, Escalate) and asked == 3


# ---- config errors ------------------------------------------------------------------
def test_options_are_read_from_yaml(tmp_path: Path) -> None:
    f = tmp_path / "engine.yaml"
    f.write_text("confirm_threshold_by_class:\n  blast: 0.97\nask_first_pairs:\n"
                 "  blast+tungro: true\n  hispa+normal: false\n", encoding="utf-8")
    cfg = load_engine_config(f)
    assert cfg["confirm_threshold_by_class"] == {"blast": 0.97}
    assert cfg["ask_first_pairs"] == [("blast", "tungro")]


@pytest.mark.parametrize("kw", [
    {"confirm_threshold_by_class": {"blast": 1.5}},
    {"confirm_threshold_by_class": {"blast": "high"}},
    {"ask_first_pairs": [("blast",)]},
    {"ask_first_pairs": [("blast", "blast")]},
])
def test_bad_option_values_are_rejected(kw: dict) -> None:
    with pytest.raises(ValueError):
        KrishimitraEngine(**kw)


@pytest.mark.parametrize("kw", [
    {"confirm_threshold_by_class": {"blastt": 0.97}}, {"ask_first_pairs": [("blast", "tungroo")]},
])
def test_unknown_disease_is_rejected_not_ignored(kw: dict) -> None:
    with pytest.raises(ValueError, match="unknown diseases"):
        KrishimitraEngine(**kw).start(SURE, CTX, REAL, CFG)


# ---- split --------------------------------------------------------------------------
def test_no_photo_or_duplicate_group_is_in_both_halves() -> None:
    rows, half = load_sets(REAL)
    clean = {source_photo(r.image_id) for r in rows["clean"]}
    hard = {source_photo(r.image_id) for r in rows["hard"]}
    assert len(clean) == 1514 and len(hard) == 300 and hard <= clean
    assert set(half) == clean and set(half.values()) == {TUNING, HOLDOUT}
    groups, seen = load_groups(ROOT / "training" / "splits.csv"), {}
    for s, h in half.items():
        assert seen.setdefault(groups[s], h) == h


def test_source_photo() -> None:
    assert source_photo("100039__dark_s1.jpg") == source_photo("100039.jpg") == "100039"
