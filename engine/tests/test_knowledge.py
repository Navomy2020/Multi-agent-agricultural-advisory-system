"""Tests for InMemoryKnowledgeRepo on the toy table (made-up data, not agronomy)."""

import math
from datetime import date
from pathlib import Path

import pytest
from engine_interface import Context, InvalidOption, KnowledgeRepo, UnknownQuestion

from engine.context import (
    UnknownDisease,
    UnknownSeason,
    context_prior,
    load_context_table,
    load_disease_ids,
    load_stages_config,
)
from engine.knowledge import COLUMNS, NOT_SURE, InMemoryKnowledgeRepo, normalise_levels

TOY = Path(__file__).parent / "fixtures" / "toy_likelihoods.csv"
SAMPLE = Path(__file__).resolve().parents[2] / "docs/contracts/samples/likelihoods.csv"
TOY_DISEASES = ["tungro", "blast", "downy_mildew", "brown_spot"]


@pytest.fixture(scope="module")
def repo() -> KnowledgeRepo:
    return InMemoryKnowledgeRepo(TOY)


def write_csv(path: Path, rows: list[str], header: str = ",".join(COLUMNS)) -> Path:
    path.write_text("\n".join([header, *rows]) + "\n", encoding="utf-8")
    return path


def row(d: str, q: str, o: str, level: str) -> str:
    return f"{d},{q},{o},{level},TOY,made up,"


def all_values(repo: KnowledgeRepo) -> dict[tuple[str, str, str], float]:
    return {
        (d, q, o): repo.likelihood(d, q, o)
        for d in repo.diseases()
        for q in repo.questions()
        for o in repo.options(q)
    }


# --- the toy file ---------------------------------------------------------
def test_toy_file_is_marked_and_has_the_agreed_shape(repo):
    lines = TOY.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "# TOY DATA - not agronomy, tests only"
    assert lines[1] == ",".join(COLUMNS)
    assert list(dict.fromkeys(ln.split(",")[0] for ln in lines[2:])) == TOY_DISEASES
    assert len(repo.questions()) == 3
    for q in repo.questions():
        assert NOT_SURE in repo.options(q)
        assert len(repo.options(q)) - 1 in (2, 3)


def test_diseases_are_the_cnn_classes(repo):
    assert repo.diseases() == load_disease_ids()


# --- level -> number -> normalise -----------------------------------------
@pytest.mark.parametrize("path", [TOY, SAMPLE], ids=["toy", "b_sample"])
def test_sums_to_one_and_never_0_or_1(path):
    r = InMemoryKnowledgeRepo(path)
    assert r.questions()
    for d in r.diseases():
        for q in r.questions():
            values = [r.likelihood(d, q, o) for o in r.options(q)]
            assert math.fsum(values) == pytest.approx(1, abs=1e-12)
            assert all(0 < v < 1 for v in values)


def test_day0_rule_without_not_sure():
    # ENGINE.md §9 example: 0.6 / 0.3 / 0.05, sum 0.95.
    p = normalise_levels({"diamond": "often", "oval": "sometimes", "streak": "rarely"})
    assert p == pytest.approx({"diamond": 0.63158, "oval": 0.31579, "streak": 0.05263}, abs=1e-12)


def test_rounding_remainder_goes_to_the_largest_option():
    # 1/3 each rounds to 0.33333; the missing 0.00001 goes to the first of the tie.
    p = normalise_levels({"a": "often", "b": "often", "c": "often"})
    assert p == pytest.approx({"a": 0.33334, "b": 0.33333, "c": 0.33333}, abs=1e-12)


def test_toy_value_by_hand(repo):
    # tungro / q_toy_one: 0.9, 0.3, 0.05 over 1.25 = 0.72, 0.24, 0.04, times 3/4.
    got = {o: repo.likelihood("tungro", "q_toy_one", o) for o in repo.options("q_toy_one")}
    assert got == pytest.approx({"opt_a": 0.54, "opt_b": 0.18, "opt_c": 0.03, NOT_SURE: 0.25})


def test_pair_without_rows_is_uniform(repo):
    for q in repo.questions():
        n = len(repo.options(q))
        assert all(repo.likelihood("hispa", q, o) == 1 / n for o in repo.options(q))


# --- not_sure -------------------------------------------------------------
def test_not_sure_is_identical_for_every_disease(repo):
    for q in repo.questions():
        values = {repo.likelihood(d, q, NOT_SURE) for d in repo.diseases()}
        assert values == {1 / len(repo.options(q))}


def test_answering_not_sure_does_not_change_the_posterior(repo):
    ids = repo.diseases()
    prior = {d: (i + 1) / sum(range(1, len(ids) + 1)) for i, d in enumerate(ids)}
    for q in repo.questions():
        joint = {d: prior[d] * repo.likelihood(d, q, NOT_SURE) for d in ids}
        total = math.fsum(joint.values())
        assert {d: v / total for d, v in joint.items()} == pytest.approx(prior, rel=1e-12)


def test_not_sure_level_word_is_ignored():
    levels = {"a": "always", "b": "rarely"}
    results = [normalise_levels({**levels, NOT_SURE: w}) for w in ("always", "rarely")]
    assert results[0] == results[1]


# --- errors ---------------------------------------------------------------
def test_unknown_question_raises(repo):
    with pytest.raises(UnknownQuestion):
        repo.options("q_nope")
    with pytest.raises(UnknownQuestion):
        repo.likelihood("blast", "q_nope", "opt_a")


def test_unknown_option_raises(repo):
    with pytest.raises(InvalidOption):
        repo.likelihood("blast", "q_toy_one", "nope")
    with pytest.raises(InvalidOption):  # also for a disease with no rows
        repo.likelihood("hispa", "q_toy_two", "opt_c")


def test_unknown_disease_raises(repo, tmp_path):
    with pytest.raises(UnknownDisease):
        repo.likelihood("nope", "q_toy_one", "opt_a")
    rows = [row("nope", "q_x", "a", "often"), row("nope", "q_x", "b", "often")]
    with pytest.raises(UnknownDisease):
        InMemoryKnowledgeRepo(write_csv(tmp_path / "x.csv", rows))


A, B = row("blast", "q_x", "a", "often"), row("blast", "q_x", "b", "often")


@pytest.mark.parametrize(
    "rows, message",
    [
        ([A, row("blast", "q_x", "b", "usually")], "unknown level"),
        ([A, B, B], "duplicate row"),
        ([A, B, row("tungro", "q_x", "a", "often")], "no row for options"),
        ([A, row("blast", "q_x", NOT_SURE, "rarely")], "at least 2 real options"),
    ],
)
def test_bad_rows_raise(tmp_path, rows, message):
    with pytest.raises(ValueError, match=message):
        InMemoryKnowledgeRepo(write_csv(tmp_path / "x.csv", rows))


def test_wrong_header_raises(tmp_path):
    with pytest.raises(ValueError, match="columns"):
        InMemoryKnowledgeRepo(write_csv(tmp_path / "x.csv", [A, B], header="disease_id,level"))


# --- determinism ----------------------------------------------------------
def test_same_result_twice(repo):
    first = all_values(repo)
    assert all_values(repo) == first
    other = InMemoryKnowledgeRepo(TOY)
    assert all_values(other) == first
    assert list(all_values(other)) == list(first)


def test_callers_cannot_change_the_repo(repo):
    before = all_values(repo)
    repo.diseases().clear()
    repo.questions().clear()
    repo.options("q_toy_one").clear()
    repo.train_prior().clear()
    assert all_values(repo) == before
    assert repo.train_prior()


# --- priors ---------------------------------------------------------------
def test_priors(repo):
    train = repo.train_prior()
    assert set(train) == set(repo.diseases())
    assert math.fsum(train.values()) == pytest.approx(1, abs=1e-9)
    # 35 days after sowing is vegetative: must agree with C1.
    ctx = Context(date(2026, 6, 15), "virippu", None, date(2026, 7, 20))
    c1 = context_prior(ctx, load_context_table(), load_stages_config())
    assert repo.context_prior("vegetative", "virippu", None) == pytest.approx(c1)
    with pytest.raises(UnknownSeason):
        repo.context_prior("vegetative", "summer", None)
    with pytest.raises(ValueError):
        repo.context_prior("flowering", "virippu", None)
