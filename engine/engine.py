"""C3 part 2: the real engine.  ``start`` / ``start_symptom_only`` / ``answer``.

Implements the ``Engine`` protocol of docs/contracts/engine_interface.py
(ENGINE.md §3-§5):

    p0(d)   ∝ p_cnn(d) / P_train(d) * pi_ctx(d | stage, season)   (engine.posterior)
    new(d)  ∝ old(d) * P(option | d, question)        log space, likelihood floored

Stop rules, in this order, at the start and after every answer:
    a) max post >= confirm_threshold          -> Confirm(argmax)
    b) questions counted == max_questions     -> Escalate(low_confidence)
    c) no question left, or best EIG < min_info_gain_bits
                                              -> Escalate(no_separating_question)
    d) otherwise                              -> Ask(question with the best EIG)

So the CNN alone may confirm with zero questions.

``not_sure`` is not evidence: the update is skipped by option id and its stored
likelihood is never read (member B keeps a p = 0.5 placeholder for it in the
database).  Normalised like a real option it would push the belief towards ``normal``
(engine/NOTES.md, "C4 - Day 9").  Question choice leaves it out too.  Whether a ``not_sure`` answer counts toward ``max_questions`` is the flag
``not_sure_counts_as_question`` in engine/config/engine.yaml (default true).

G45 (crop stage): a question is asked only at the stages listed for it
(questions.csv ``stages``).  ``start`` derives the stage from the context.  The
contract's ``answer`` takes no context, so it accepts an optional ``ctx`` keyword
(an addition to the contract).  Without it the questions after the first are chosen
with no stage filter; A should pass the case's context on every ``answer`` call.

The CNN probabilities arrive already temperature-scaled (A applies T); T is never
applied here.  Follow-up (C6) is not written yet: ``followup`` uses the stub's rules.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import numpy as np
from engine_interface import (
    Ask,
    CaseAlreadyDecided,
    CnnOutput,
    Confirm,
    Context,
    DiseaseId,
    EngineConfig,
    EngineState,
    Escalate,
    FollowupInput,
    FollowupResult,
    InvalidOption,
    KnowledgeRepo,
    NextStep,
    OptionId,
    QuestionAlreadyAnswered,
    QuestionId,
    Stage,
    UnknownQuestion,
)
from stub_engine import StubEngine

from engine.context import (
    CONFIG_DIR,
    SowingDateTooOld,
    crop_stage,
    days_after_sowing,
    duration_group_for,
    load_stages_config,
    parse_simple_yaml,
)
from engine.knowledge import NOT_SURE
from engine.posterior import ImageStart, _check_distribution, initial_posterior
from engine.question_select import next_question

ENGINE_VERSION = "krishimitra-engine-0.2"
_DEFAULT_CFG = EngineConfig()


def load_engine_config(path: Path | None = None) -> dict[str, bool]:
    """Read engine.yaml.  ``not_sure_counts_as_question`` must be true or false."""
    raw = parse_simple_yaml((path or CONFIG_DIR / "engine.yaml").read_text("utf-8"))
    flag = str(raw.get("not_sure_counts_as_question", "true")).lower()
    if flag not in ("true", "false"):
        raise ValueError(f"not_sure_counts_as_question must be true/false, got {flag!r}")
    return {"not_sure_counts_as_question": flag == "true"}


def field_stage(ctx: Context) -> Stage:
    """Crop stage from the context, with C1's rules (engine/config/stages.yaml)."""
    cfg = load_stages_config()
    das = days_after_sowing(ctx.sowing_date, ctx.today)
    if das > cfg["max_das"]:
        raise SowingDateTooOld(f"{das} days after sowing exceeds max {cfg['max_das']}")
    return crop_stage(das, duration_group_for(ctx.variety, cfg), cfg)


def argmax(post: dict[DiseaseId, float]) -> DiseaseId:
    """Highest probability; ties go to the smaller disease_id."""
    return min(post, key=lambda d: (-post[d], d))


def _normalise_log(ids: list[DiseaseId], log_p: np.ndarray) -> dict[DiseaseId, float]:
    log_p = log_p - log_p.max()
    p = np.exp(log_p)
    p /= p.sum()
    return {d: float(v) for d, v in zip(ids, p)}


def update(
    posterior: dict[DiseaseId, float],
    question_id: QuestionId,
    option_id: OptionId,
    repo: KnowledgeRepo,
    floor: float,
) -> dict[DiseaseId, float]:
    """new(d) ∝ old(d) * max(P(option | d), floor), in log space, normalised.

    ``not_sure`` returns the old posterior unchanged without reading its likelihood.
    So does an option with the same likelihood for every disease, so rounding
    cannot move the belief.
    """
    if option_id == NOT_SURE:
        return dict(posterior)
    ids = sorted(posterior)
    like = [max(repo.likelihood(d, question_id, option_id), floor) for d in ids]
    if all(v == like[0] for v in like):
        return dict(posterior)
    log_p = np.log([posterior[d] for d in ids]) + np.log(like)
    return _normalise_log(ids, log_p)


class KrishimitraEngine:
    """Pure and stateless; every call returns a new state.

    ``not_sure_counts_as_question``: None reads engine/config/engine.yaml.
    """

    engine_version: str = ENGINE_VERSION

    def __init__(self, not_sure_counts_as_question: bool | None = None) -> None:
        if not_sure_counts_as_question is None:
            not_sure_counts_as_question = load_engine_config()["not_sure_counts_as_question"]
        self.not_sure_counts_as_question = not_sure_counts_as_question

    # ------------------------------------------------------------------
    def start(
        self, cnn: CnnOutput, ctx: Context, repo: KnowledgeRepo, cfg: EngineConfig
    ) -> NextStep:
        ids = sorted(repo.diseases())
        stage = field_stage(ctx)
        pi_ctx = repo.context_prior(stage, ctx.season, ctx.variety)
        first = initial_posterior(
            cnn.probs, None, cfg, ood=cnn.ood, diseases=ids,
            train_prior=repo.train_prior(), pi_ctx=pi_ctx,
        )
        if not isinstance(first, ImageStart):  # OOD: run the symptom-only path
            return self._symptom_only(pi_ctx, ids, stage, repo, cfg)
        state = EngineState(first.posterior, (), (), "image", self.engine_version)
        return self._decide(state, repo, cfg, stage)

    def start_symptom_only(
        self, ctx: Context, repo: KnowledgeRepo, cfg: EngineConfig
    ) -> NextStep:
        ids = sorted(repo.diseases())
        stage = field_stage(ctx)
        pi_ctx = repo.context_prior(stage, ctx.season, ctx.variety)
        return self._symptom_only(pi_ctx, ids, stage, repo, cfg)

    def answer(
        self,
        state: EngineState,
        question_id: QuestionId,
        option_id: OptionId,
        repo: KnowledgeRepo,
        cfg: EngineConfig,
        *,
        ctx: Context | None = None,
    ) -> NextStep:
        """Record one answer and decide again.  Checks, in the contract's order:
        CaseAlreadyDecided, QuestionAlreadyAnswered, UnknownQuestion, InvalidOption.
        The input state is never mutated.  ``ctx`` (optional, not in the contract)
        gives the crop stage for the G45 question filter."""
        if state.status != "open":
            raise CaseAlreadyDecided(state.status)
        if any(q == question_id for q, _ in state.answers):
            raise QuestionAlreadyAnswered(question_id)
        pending = state.asked[-1] if len(state.asked) > len(state.answers) else None
        if question_id not in repo.questions() or question_id != pending:
            raise UnknownQuestion(question_id)
        if option_id not in repo.options(question_id):
            raise InvalidOption(option_id)

        new = replace(
            state,
            posterior=update(state.posterior, question_id, option_id, repo, cfg.prob_floor),
            answers=state.answers + ((question_id, option_id),),
        )
        return self._decide(new, repo, cfg, field_stage(ctx) if ctx else None)

    def followup(
        self, inp: FollowupInput, cfg: EngineConfig = _DEFAULT_CFG
    ) -> FollowupResult:
        """C6 is not written yet: the contract stub's rules table."""
        return StubEngine().followup(inp, cfg)

    # ------------------------------------------------------------------
    def questions_counted(self, state: EngineState) -> int:
        """Answers that count toward ``max_questions`` (see the not_sure flag)."""
        if self.not_sure_counts_as_question:
            return len(state.answers)
        return sum(o != NOT_SURE for _, o in state.answers)

    def _symptom_only(
        self, pi_ctx: dict[DiseaseId, float], ids: list[DiseaseId], stage: Stage,
        repo: KnowledgeRepo, cfg: EngineConfig,
    ) -> NextStep:
        _check_distribution(pi_ctx, ids, "pi_ctx", tol=1e-9, require_positive=False)
        log_p = np.log(np.maximum([pi_ctx[d] for d in ids], cfg.prob_floor))
        state = EngineState(
            _normalise_log(ids, log_p), (), (), "symptom_only", self.engine_version
        )
        return self._decide(state, repo, cfg, stage)

    def _decide(
        self, state: EngineState, repo: KnowledgeRepo, cfg: EngineConfig, stage: Stage | None
    ) -> NextStep:
        post = state.posterior
        top = argmax(post)
        if post[top] >= cfg.confirm_threshold:  # a
            return Confirm(top, post[top], replace(state, status="confirmed"))
        if self.questions_counted(state) >= cfg.max_questions:  # b
            return Escalate("low_confidence", replace(state, status="escalated"))
        best = next_question(state, repo, cfg, stage)
        if best is None or best[1] < cfg.min_info_gain_bits:  # c
            return Escalate("no_separating_question", replace(state, status="escalated"))
        q = best[0]  # d
        return Ask(q, len(state.asked) + 1, replace(state, asked=state.asked + (q,)))
