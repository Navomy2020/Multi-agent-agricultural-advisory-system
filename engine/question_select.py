"""C3 part 1: choose the next question by expected information gain (ENGINE.md §5).

    P(o)        = sum_d post(d) * P(o | d, q)
    post(d | o) = post(d) * P(o | d, q) / P(o)
    EIG(q)      = H(post) - sum_o P(o) * H(post | o)          (bits)

``o`` runs over the real options only, renormalised to sum to 1 per disease.
``not_sure`` is left out: it is not evidence, its stored value is a placeholder (0.5 in
the database, 1/n in InMemoryKnowledgeRepo), and counting it would shrink the EIG by
1 - 1/n, which favours questions with more options (engine/NOTES.md, "C4 - Day 9").

The module is not called ``select.py``: with engine/ on sys.path that name would hide
the standard library's ``select`` (engine/NOTES.md, "C3 - Day 6").

G45: with a crop stage given, a question is a candidate only if its ``stages`` include
that stage (see ``allowed_at``).

No belief update and no stop rule here.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence

import numpy as np
from engine_interface import (
    DiseaseId,
    EngineConfig,
    EngineState,
    KnowledgeRepo,
    QuestionId,
    Stage,
)

from engine.knowledge import NOT_SURE

# EIGs closer than this are a tie, so float rounding cannot beat the question_id rule.
EIG_TIE_TOL = 1e-12


def _log_sum_exp(x: np.ndarray) -> float:
    top = float(x.max())
    return top + math.log(math.fsum(np.exp(x - top)))


def _entropy_bits(log_p: np.ndarray) -> float:
    """H(p) in bits.  A p that underflows to 0 contributes 0 (its log stays finite)."""
    return -math.fsum(np.exp(log_p) * log_p) / math.log(2)


def _log_posterior(
    posterior: Mapping[DiseaseId, float], top_k: int | None
) -> tuple[list[DiseaseId], np.ndarray]:
    """Sorted disease ids and their normalised log probabilities.

    ``top_k`` keeps only the k most probable diseases (ties: smaller id first).  A
    probability of exactly 0 is left out: 0 * log 0 = 0.
    """
    for d, p in posterior.items():
        if not math.isfinite(p) or p < 0:
            raise ValueError(f"posterior[{d!r}] = {p!r}")
    ids = sorted(d for d, p in posterior.items() if p > 0)
    if not ids:
        raise ValueError("the posterior has no positive value")
    if top_k is not None:
        if top_k < 1:
            raise ValueError(f"eig_top_k must be at least 1, got {top_k}")
        ids = sorted(sorted(ids, key=lambda d: (-posterior[d], d))[:top_k])
    log_p = np.log([posterior[d] for d in ids])
    return ids, log_p - _log_sum_exp(log_p)


def _eig(
    ids: Sequence[DiseaseId], log_post: np.ndarray, question_id: QuestionId, repo: KnowledgeRepo
) -> float:
    options = [o for o in repo.options(question_id) if o != NOT_SURE]
    like = np.array([[repo.likelihood(d, question_id, o) for d in ids] for o in options])
    log_like = np.log(like) - np.log(like.sum(axis=0))
    terms = [_entropy_bits(log_post)]
    for row in log_like:
        log_joint = log_post + row
        log_p_option = _log_sum_exp(log_joint)
        terms.append(-math.exp(log_p_option) * _entropy_bits(log_joint - log_p_option))
    return max(0.0, math.fsum(terms))  # below 0 only by rounding


def expected_information_gain(
    posterior: Mapping[DiseaseId, float],
    question_id: QuestionId,
    repo: KnowledgeRepo,
    top_k: int | None = None,
) -> float:
    """EIG of one question in bits.  Raises UnknownQuestion for an unknown id."""
    ids, log_post = _log_posterior(posterior, top_k)
    return _eig(ids, log_post, question_id, repo)


def allowed_at(repo: KnowledgeRepo, question_id: QuestionId, stage: Stage | None) -> bool:
    """G45: may ``question_id`` be asked at crop ``stage``?

    The stages come from ``repo.question_stages`` (questions.csv ``stages`` column,
    DECISIONS.md G45).  That method is not in the frozen ``KnowledgeRepo`` protocol,
    so a repo without it, or ``stage=None`` (stage unknown), allows every question.
    """
    if stage is None:
        return True
    stages_of = getattr(repo, "question_stages", None)
    return stages_of is None or stage in stages_of(question_id)


def next_question(
    state: EngineState,
    repo: KnowledgeRepo,
    cfg: EngineConfig,
    stage: Stage | None = None,
) -> tuple[QuestionId, float] | None:
    """The unasked question with the highest EIG, and that EIG in bits.

    Only questions allowed at the crop ``stage`` are considered (G45); ``None`` skips
    that filter.  Ties go to the smaller ``question_id``.  None if no question is
    left.  ``cfg.eig_top_k`` is the only setting used; ``min_info_gain_bits`` is a
    stop rule and is left to the caller.
    """
    left = sorted(
        q for q in set(repo.questions()) - set(state.asked) if allowed_at(repo, q, stage)
    )
    if not left:
        return None
    ids, log_post = _log_posterior(state.posterior, cfg.eig_top_k)
    eig = {q: _eig(ids, log_post, q, repo) for q in left}
    best = max(eig.values())
    choice = next(q for q in left if eig[q] >= best - EIG_TIE_TOL)
    return choice, eig[choice]
