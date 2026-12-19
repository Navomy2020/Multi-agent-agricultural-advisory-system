"""PostgresKnowledgeRepo: C's ``KnowledgeRepo`` contract, read from B's seeded tables.

In plain words: the engine never talks to the database. It asks a "repo" object things
like "what are the options of this question?" and "how likely is this answer for this
disease?". C wrote one repo that reads CSV files (``engine/knowledge.py``); this is the
same thing reading PostgreSQL. It must give the engine exactly the same numbers.

What comes from where:

* diseases, questions (+ crop stages), options, likelihood p: the knowledge tables.
* train prior: ``engine/config/train_prior.json`` (class frequencies of the CNN's train
  split). It is not in the database. Same loader as C's repo.
* context prior: C's table ``engine/config/context_prior.csv`` and ``stages.yaml``. Same.

Likelihood rule (same as C's ``normalise_levels``): ``likelihoods.p`` is normalised over
the REAL options only; ``not_sure`` rows hold a placeholder 0.5 which is NOT read. With n
options, ``not_sure`` included, ``not_sure`` is 1/n and the real options share the
other 1 - 1/n, so "options sum to 1" holds. The engine never uses the ``not_sure`` value.
A (disease, question) pair with no rows is uniform, 1/n.

Everything is read once, when the repo is created (4 small queries), so the engine's
thousands of lookups never touch the database. Create one per request.
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import engine_path  # noqa: F401  (puts the engine on sys.path; keep before "engine" imports)
from app.db.models import Disease, Likelihood, QuestionOption, SymptomQuestion
from app.engine_contract import engine_interface as ei
from engine.context import (
    SEASONS,
    STAGES,
    UnknownDisease,
    UnknownSeason,
    load_context_table,
    load_stages_config,
)
from engine.posterior import load_train_prior

NOT_SURE = "not_sure"


@dataclass(frozen=True)
class OptionView:
    """What the app needs to show one answer option (message keys, never sentences)."""

    option_id: str
    label_key: str
    image_hint_url: str | None


@dataclass(frozen=True)
class QuestionView:
    question_id: str
    text_key: str
    options: tuple[OptionView, ...]


class PostgresKnowledgeRepo:
    """Read-only ``KnowledgeRepo`` backed by the knowledge tables."""

    def __init__(self, session: Session) -> None:
        self._diseases: list[str] = list(session.scalars(select(Disease.id).order_by(Disease.id)))

        questions = session.execute(
            select(SymptomQuestion.id, SymptomQuestion.text_key, SymptomQuestion.stages).order_by(
                SymptomQuestion.id
            )
        ).all()
        self._text_key = {q.id: q.text_key for q in questions}
        self._stages = {q.id: frozenset(str(s) for s in q.stages) for q in questions}

        # Options: real ones by id, "not_sure" last (the database has no position column).
        self._option_rows: dict[str, list[OptionView]] = defaultdict(list)
        option_query = select(QuestionOption).order_by(
            QuestionOption.question_id, QuestionOption.option_id == NOT_SURE, QuestionOption.option_id
        )
        for o in session.scalars(option_query):
            self._option_rows[o.question_id].append(OptionView(o.option_id, o.label_key, o.image_hint_url))

        # Like C's repo, only questions that have likelihood rows are known to the engine.
        p_rows: dict[tuple[str, str], dict[str, float]] = defaultdict(dict)
        with_likelihoods: set[str] = set()
        for lk in session.scalars(select(Likelihood)):
            with_likelihoods.add(lk.question_id)
            p_rows[lk.disease_id, lk.question_id][lk.option_id] = float(lk.p)
        self._questions = [q for q in self._text_key if q in with_likelihoods]

        self._p: dict[tuple[str, str], dict[str, float]] = {}
        for (disease, question), row in p_rows.items():
            options = [o.option_id for o in self._option_rows[question]]
            real = {o: row[o] for o in options if o != NOT_SURE and o in row}
            missing = [o for o in options if o != NOT_SURE and o not in row]
            if missing:
                raise ValueError(f"likelihoods for {(disease, question)} miss options {missing}")
            if NOT_SURE in options:
                not_sure = 1 / len(options)  # same arithmetic as engine/knowledge.py
                real = {o: v * (1 - not_sure) for o, v in real.items()}
                real[NOT_SURE] = not_sure
            self._p[disease, question] = real

        self._train_prior = load_train_prior()
        self._context_table = load_context_table()
        self._weight_floor = float(load_stages_config()["weight_floor"])

    # ---- the KnowledgeRepo contract -------------------------------------------------
    def diseases(self) -> Sequence[str]:
        return list(self._diseases)

    def questions(self) -> Sequence[str]:
        return list(self._questions)

    def options(self, question_id: str) -> Sequence[str]:
        if question_id not in self._questions:
            raise ei.UnknownQuestion(question_id)
        return [o.option_id for o in self._option_rows[question_id]]

    def likelihood(self, disease_id: str, question_id: str, option_id: str) -> float:
        options = self.options(question_id)
        if option_id not in options:
            raise ei.InvalidOption(f"{option_id!r} is not an option of {question_id!r}")
        if disease_id not in self._diseases:
            raise UnknownDisease(disease_id)
        row = self._p.get((disease_id, question_id))
        return 1 / len(options) if row is None else row[option_id]

    def train_prior(self) -> dict[str, float]:
        return dict(self._train_prior)

    def context_prior(self, stage: str, season: str, variety: str | None) -> dict[str, float]:
        """Same table and floor as C's repo. ``variety`` has no effect: no variety data."""
        if stage not in STAGES:
            raise ValueError(f"unknown stage: {stage!r}")
        if season not in SEASONS:
            raise UnknownSeason(f"unknown season: {season!r}")
        floor = self._weight_floor
        raw = {
            d: max(self._context_table.get((d, stage, season), floor), floor) for d in self._diseases
        }
        total = math.fsum(raw.values())
        return {d: w / total for d, w in raw.items()}

    # ---- not part of the contract; the engine uses it if present (G45) --------------
    def question_stages(self, question_id: str) -> frozenset[str]:
        """Crop stages at which the question may be asked (all four if none are listed)."""
        self.options(question_id)  # UnknownQuestion for an unknown id
        return self._stages.get(question_id) or frozenset(STAGES)

    # ---- for the API: what to show the farmer ---------------------------------------
    def question_view(self, question_id: str) -> QuestionView:
        self.options(question_id)
        return QuestionView(question_id, self._text_key[question_id], tuple(self._option_rows[question_id]))
