"""Simulated farmers (C4).  Each one answers a question for a known TRUE disease.

    honest   : samples an option from P(option | true disease, question), the same
               likelihood table the engine uses.  ``not_sure`` is left out and the
               other options renormalised: the repo gives ``not_sure`` 1/n for every
               disease (engine/knowledge.py), which is the engine's rule, not a
               farmer's behaviour.
    unsure   : like honest, but answers ``not_sure`` with probability ``x``
               (only if the question offers ``not_sure``; otherwise honest).
    mistaken : like honest, but with probability ``y`` picks one of the OTHER real
               options (not the one the honest draw gave), uniformly at random.

Every answer takes a seeded ``random.Random`` from the caller, so runs repeat
exactly.  Every farmer draws exactly three random numbers per answer, so one
answer's outcome never shifts the draws for the next.
"""

from __future__ import annotations

import random
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from engine_interface import DiseaseId, KnowledgeRepo, OptionId, QuestionId

from engine.knowledge import NOT_SURE


class Farmer(Protocol):
    name: str

    def answer(
        self, true_disease: DiseaseId, question_id: QuestionId, repo: KnowledgeRepo,
        rng: random.Random,
    ) -> OptionId: ...


def real_options(repo: KnowledgeRepo, question_id: QuestionId) -> list[OptionId]:
    return [o for o in repo.options(question_id) if o != NOT_SURE]


def honest_distribution(
    true_disease: DiseaseId, question_id: QuestionId, repo: KnowledgeRepo
) -> dict[OptionId, float]:
    """P(option | true disease) over the real options, renormalised (no not_sure)."""
    opts = real_options(repo, question_id)
    w = [repo.likelihood(true_disease, question_id, o) for o in opts]
    total = sum(w)
    return {o: v / total for o, v in zip(opts, w)}


def _sample(dist: dict[OptionId, float], u: float) -> OptionId:
    acc = 0.0
    for o, p in dist.items():
        acc += p
        if u < acc:
            return o
    return next(reversed(dist))  # u within rounding of 1


def _draws(rng: random.Random) -> tuple[float, float, float]:
    """coin (unsure / mistaken?), u (honest sample), v (which wrong option)."""
    return rng.random(), rng.random(), rng.random()


def _pick_other(options: Sequence[OptionId], honest: OptionId, u: float) -> OptionId:
    others = [o for o in options if o != honest]
    return others[min(int(u * len(others)), len(others) - 1)]


@dataclass(frozen=True)
class HonestFarmer:
    name: str = "honest"

    def answer(self, true_disease, question_id, repo, rng):
        _, u, _ = _draws(rng)
        return _sample(honest_distribution(true_disease, question_id, repo), u)


@dataclass(frozen=True)
class UnsureFarmer:
    x: float = 0.3
    name: str = "unsure"

    def answer(self, true_disease, question_id, repo, rng):
        coin, u, _ = _draws(rng)
        if coin < self.x and NOT_SURE in repo.options(question_id):
            return NOT_SURE
        return _sample(honest_distribution(true_disease, question_id, repo), u)


@dataclass(frozen=True)
class MistakenFarmer:
    y: float = 0.2
    name: str = "mistaken"

    def answer(self, true_disease, question_id, repo, rng):
        coin, u, v = _draws(rng)
        dist = honest_distribution(true_disease, question_id, repo)
        honest = _sample(dist, u)
        if coin < self.y and len(dist) > 1:
            return _pick_other(list(dist), honest, v)
        return honest


def make_farmer(kind: str, x: float = 0.3, y: float = 0.2) -> Farmer:
    if kind == "honest":
        return HonestFarmer()
    if kind == "unsure":
        return UnsureFarmer(x=x)
    if kind == "mistaken":
        return MistakenFarmer(y=y)
    raise ValueError(f"unknown farmer {kind!r}")
