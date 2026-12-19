"""PostgresKnowledgeRepo gives the engine exactly C's numbers (real PostgreSQL, seeded)."""

import math
from pathlib import Path

import pytest

from app import engine_path  # noqa: F401
from app.config import REPO_ROOT
from app.engine_contract import engine_interface as ei
from app.knowledge.repo import PostgresKnowledgeRepo
from engine.knowledge import InMemoryKnowledgeRepo

LIKELIHOODS = Path(REPO_ROOT / "knowledge" / "likelihoods.csv")


@pytest.fixture(scope="module")
def pair(seeded_engine):
    from sqlalchemy.orm import Session

    with Session(seeded_engine) as session:
        yield PostgresKnowledgeRepo(session), InMemoryKnowledgeRepo(LIKELIHOODS)


def test_same_diseases_questions_and_options(pair) -> None:
    pg, csv_repo = pair
    assert sorted(pg.diseases()) == sorted(csv_repo.diseases())
    assert sorted(pg.questions()) == sorted(csv_repo.questions())
    for q in csv_repo.questions():
        assert sorted(pg.options(q)) == sorted(csv_repo.options(q))


def test_five_questions_have_exactly_the_same_numbers(pair) -> None:
    pg, csv_repo = pair
    five = sorted(csv_repo.questions())[:5]
    assert len(five) == 5
    checked = 0
    for q in five:
        for d in csv_repo.diseases():
            for o in csv_repo.options(q):
                a, b = pg.likelihood(d, q, o), csv_repo.likelihood(d, q, o)
                # Same numbers; the database keeps 5 decimals, so allow only float noise.
                assert math.isclose(a, b, rel_tol=0, abs_tol=1e-12), (d, q, o, a, b)
                checked += 1
    assert checked >= 5 * 10 * 2


def test_options_of_a_question_sum_to_one_and_stay_above_zero(pair) -> None:
    pg, _ = pair
    for q in pg.questions():
        for d in pg.diseases():
            values = [pg.likelihood(d, q, o) for o in pg.options(q)]
            assert math.isclose(sum(values), 1.0, abs_tol=1e-9)
            assert min(values) > 0


def test_stages_train_prior_and_context_prior_match(pair) -> None:
    pg, csv_repo = pair
    for q in csv_repo.questions():
        assert pg.question_stages(q) == csv_repo.question_stages(q)
    assert pg.train_prior() == csv_repo.train_prior()
    for stage in ("seedling", "reproductive"):
        assert pg.context_prior(stage, "mundakan", None) == csv_repo.context_prior(stage, "mundakan", None)


def test_unknown_question_and_option_raise_the_contract_errors(pair) -> None:
    pg, _ = pair
    q = pg.questions()[0]
    with pytest.raises(ei.UnknownQuestion):
        pg.options("q_nonsense")
    with pytest.raises(ei.InvalidOption):
        pg.likelihood(pg.diseases()[0], q, "nonsense")
