"""C3 part 1 tests: next question by expected information gain (toy table, not agronomy)."""

import copy
import math
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from engine_interface import EngineConfig, EngineState

from engine.context import load_disease_ids
from engine.knowledge import NOT_SURE, InMemoryKnowledgeRepo
from engine.question_select import expected_information_gain, next_question

ROOT = Path(__file__).resolve().parents[2]
TOY = InMemoryKnowledgeRepo(Path(__file__).parent / "fixtures" / "toy_likelihoods.csv")
REAL = InMemoryKnowledgeRepo(ROOT / "knowledge" / "likelihoods.csv")
DISEASES = sorted(load_disease_ids())
CFG = EngineConfig()


class FakeRepo:
    """Only what question selection needs: {question: {option: {disease: P}}}."""

    def __init__(self, table):
        self.table = table

    def questions(self):
        return list(self.table)

    def options(self, q):
        return list(self.table[q])

    def likelihood(self, d, q, o):
        return self.table[q][o][d]


def state(posterior, asked=()) -> EngineState:
    return EngineState(posterior, tuple(asked), (), "image", "test")


def tied(a: str, b: str) -> dict[str, float]:
    p = {d: 0.001 for d in DISEASES}
    p[a] = p[b] = (1 - 0.001 * (len(DISEASES) - 2)) / 2
    return p


def random_posteriors(n: int = 40) -> list[dict[str, float]]:
    """From nearly flat to nearly certain."""
    rng = np.random.default_rng(0)
    out = []
    for i in range(n):
        p = np.maximum(rng.dirichlet(np.full(len(DISEASES), (3.0, 1.0, 0.3, 0.05)[i % 4])), 1e-12)
        out.append({d: float(v) for d, v in zip(DISEASES, p / p.sum())})
    return out


def entropy(values) -> float:
    return -math.fsum(v * math.log2(v) for v in values if v > 0)


# --- the number itself ----------------------------------------------------
def test_eig_matches_the_value_worked_out_by_hand():
    # post(A) = 2/3, post(B) = 1/3.   P(yes | A) = 3/4, P(yes | B) = 1/2.
    #
    # P(yes) = 2/3 * 3/4 + 1/3 * 1/2 = 1/2 + 1/6 = 2/3     post | yes = (3/4, 1/4)
    # P(no)  = 2/3 * 1/4 + 1/3 * 1/2 = 1/6 + 1/6 = 1/3     post | no  = (1/2, 1/2)
    #
    # H(2/3, 1/3) = log2(3) - 2/3      = 0.918296
    # H(3/4, 1/4) = 2 - 3/4 * log2(3)  = 0.811278
    # H(1/2, 1/2) = 1
    #
    # EIG = 0.918296 - 2/3 * 0.811278 - 1/3 * 1 = 0.044110
    #     = 3/2 * log2(3) - 7/3  exactly
    repo = FakeRepo({"q": {"yes": {"A": 3 / 4, "B": 1 / 2}, "no": {"A": 1 / 4, "B": 1 / 2}}})
    question, eig = next_question(state({"A": 2 / 3, "B": 1 / 3}), repo, CFG)
    assert question == "q"
    assert eig == pytest.approx(0.044110, abs=1e-6)
    assert eig == pytest.approx(1.5 * math.log2(3) - 7 / 3, abs=1e-12)


@pytest.mark.parametrize("repo", [TOY, REAL], ids=["toy", "b_table"])
def test_eig_is_between_0_and_the_entropy_of_the_posterior(repo):
    for p in random_posteriors():
        h = entropy(p.values())
        for q in repo.questions():
            assert 0 <= expected_information_gain(p, q, repo) <= h + 1e-12


def test_identical_levels_for_all_diseases_give_zero():
    same = {o: dict.fromkeys(DISEASES, v) for o, v in (("a", 0.7), ("b", 0.2), ("c", 0.1))}
    for p in random_posteriors():
        assert expected_information_gain(p, "q", FakeRepo({"q": same})) == pytest.approx(0, abs=1e-12)


# --- the choice -----------------------------------------------------------
@pytest.mark.parametrize(
    "a, b, expected",
    [
        # q_toy_three: tungro always opt_c, blast always opt_a.
        ("tungro", "blast", "q_toy_three"),
        # q_toy_two: downy_mildew always opt_a, brown_spot always opt_b.
        ("downy_mildew", "brown_spot", "q_toy_two"),
    ],
)
def test_two_tied_diseases_get_the_question_that_separates_them(a, b, expected):
    question, eig = next_question(state(tied(a, b)), TOY, CFG)
    assert question == expected
    assert eig == max(expected_information_gain(tied(a, b), q, TOY) for q in TOY.questions())


def test_asked_question_is_never_returned_and_none_when_all_asked():
    for p in random_posteriors(8):
        asked = []
        for _ in TOY.questions():
            question, _ = next_question(state(p, asked), TOY, CFG)
            assert question not in asked
            asked.append(question)
        assert sorted(asked) == sorted(TOY.questions())
        assert next_question(state(p, asked), TOY, CFG) is None


def test_tie_goes_to_the_smaller_question_id():
    yes, no = {"A": 0.9, "B": 0.2, "C": 0.4}, {"A": 0.1, "B": 0.8, "C": 0.6}
    p = {"A": 0.5, "B": 0.3, "C": 0.2}
    # The same question three times; option order differs, so rounding may differ too.
    table = {"q_c": {"y": yes, "n": no}, "q_a": {"n": no, "y": yes}, "q_b": {"y": yes, "n": no}}
    assert next_question(state(p), FakeRepo(table), CFG)[0] == "q_a"
    assert next_question(state(p, ["q_a"]), FakeRepo(table), CFG)[0] == "q_b"


def test_rounding_difference_does_not_beat_the_question_id():
    def question(x):
        return {"y": {"A": x, "B": 0.2}, "n": {"A": 1 - x, "B": 0.8}}

    repo = FakeRepo({"q_b": question(0.9 + 1e-14), "q_a": question(0.9)})
    p = {"A": 0.5, "B": 0.5}
    assert next_question(state(p), repo, CFG)[0] == "q_a"


def test_same_input_twice_gives_the_same_output_and_input_is_unchanged():
    for p in random_posteriors():
        s = state(p, ["q_spot_centre"])
        before = copy.deepcopy(s)
        first = next_question(s, REAL, CFG)
        assert next_question(s, REAL, CFG) == first
        assert s == before
        # The key order of the posterior does not matter either.
        assert next_question(state(dict(reversed(p.items())), s.asked), REAL, CFG) == first


# --- not_sure -------------------------------------------------------------
@pytest.mark.parametrize("repo", [TOY, REAL], ids=["toy", "b_table"])
def test_not_sure_is_left_out_of_the_information_gain(repo):
    """EIG = EIG of the same question with the not_sure option removed."""
    for p in random_posteriors(12):
        for q in repo.questions():
            assert NOT_SURE in repo.options(q)
            n = len(repo.options(q))
            share = 1 - 1 / n
            real_only = {
                o: {d: repo.likelihood(d, q, o) / share for d in DISEASES}
                for o in repo.options(q)
                if o != NOT_SURE
            }
            expected = expected_information_gain(p, q, FakeRepo({q: real_only}))
            assert expected_information_gain(p, q, repo) == pytest.approx(expected, abs=1e-12)


class StoredNotSure:
    """B's table with not_sure replaced by any value, e.g. the database's 0.5, and the
    real options summing to 1 as the database stores them."""

    def __init__(self, value):
        self.value = value

    def __getattr__(self, name):
        return getattr(REAL, name)

    def likelihood(self, d, q, o):
        if o == NOT_SURE:
            return self.value(d)
        return REAL.likelihood(d, q, o) / (1 - 1 / len(REAL.options(q)))


@pytest.mark.parametrize(
    "value", [lambda d: 0.5, lambda d: 0.55 if d == "normal" else 0.19], ids=["db_0.5", "biased"]
)
def test_stored_not_sure_value_never_changes_the_question(value):
    for p in random_posteriors():
        want, got = (next_question(state(p), r, CFG) for r in (REAL, StoredNotSure(value)))
        assert got[0] == want[0]
        assert got[1] == pytest.approx(want[1], abs=1e-12)


# --- numbers at the edge --------------------------------------------------
@pytest.mark.parametrize("tiny", [1e-12, 1e-300, 5e-324, 0.0])
def test_tiny_probability_gives_no_nan(tiny):
    p = dict.fromkeys(DISEASES, tiny)
    p["blast"] = 1.0
    with np.errstate(all="raise", under="ignore"):
        _, eig = next_question(state(p), REAL, CFG)
    assert math.isfinite(eig) and eig >= 0


def test_tiny_likelihood_gives_no_nan():
    repo = FakeRepo({"q": {"y": {"A": 1e-300, "B": 1.0}, "n": {"A": 1.0, "B": 1e-300}}})
    assert next_question(state({"A": 0.5, "B": 0.5}), repo, CFG)[1] == pytest.approx(1, abs=1e-12)


def test_bad_posterior_raises():
    for bad in ({"A": math.nan, "B": 1.0}, {"A": -0.1, "B": 1.1}, {"A": 0.0}):
        with pytest.raises(ValueError):
            next_question(state(bad), TOY, CFG)


def test_eig_top_k_uses_only_the_most_probable_diseases():
    p = tied("tungro", "blast")
    top2 = replace(CFG, eig_top_k=2)
    want = expected_information_gain({"tungro": 0.5, "blast": 0.5}, "q_toy_three", TOY)
    question, eig = next_question(state(p), TOY, top2)
    assert question == "q_toy_three"
    assert eig == pytest.approx(want, abs=1e-12)
    everything = replace(CFG, eig_top_k=len(DISEASES))
    assert next_question(state(p), TOY, everything) == next_question(state(p), TOY, CFG)
