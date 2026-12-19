"""InMemoryKnowledgeRepo: the contract's ``KnowledgeRepo`` from a likelihoods CSV.

Reads member B's ``likelihoods.csv`` format (docs/contracts/sheets_format.md §4.4)
and turns level words into P(option | disease, question):

1. word -> weight: always 0.9, often 0.6, sometimes 0.3, rarely 0.05 (ENGINE.md §9);
2. p_i = w_i / sum_j w_j per (disease, question), rounded to 5 decimals with the
   rounding remainder on the largest option (DECISIONS.md §2 item 7).  A tie goes to
   the larger option_id, as in knowledge/seed.py, so CSV and database values agree;
3. ``not_sure`` is not evidence (member C's decision; ENGINE.md does not cover it).
   Its level word is ignored.  With n options, ``not_sure`` included, it gets 1/n
   for every disease and the other options share the remaining 1 - 1/n, so the
   contract's "options sum to 1" holds.  The engine never uses the not_sure value.

A (disease, question) pair with no rows is uniform, 1/n (ENGINE.md §9).

Crop stages per question (G45) come from the ``stages`` column of ``questions.csv``
next to the likelihoods file, if there is one.  A question with no stages listed
may be asked at every stage.
"""

from __future__ import annotations

import csv
import math
from collections.abc import Sequence
from pathlib import Path

from engine_interface import (
    DiseaseId,
    InvalidOption,
    OptionId,
    QuestionId,
    Season,
    Stage,
    UnknownQuestion,
)

from engine.context import (
    SEASONS,
    STAGES,
    UnknownDisease,
    UnknownSeason,
    load_context_table,
    load_disease_ids,
    load_stages_config,
)
from engine.posterior import load_train_prior

COLUMNS = [
    "disease_id",
    "question_id",
    "option_id",
    "level",
    "pop_ref",
    "evidence_note",
    "reviewed_by",
]
LEVEL_WEIGHTS = {"always": 0.9, "often": 0.6, "sometimes": 0.3, "rarely": 0.05}
NOT_SURE: OptionId = "not_sure"
ROUND_DP = 5

# (disease_id, question_id) -> option_id -> level word
LevelTable = dict[tuple[DiseaseId, QuestionId], dict[OptionId, str]]


def load_levels(path: Path) -> LevelTable:
    """Read a likelihoods CSV.  ``#`` comment lines above the header are skipped."""
    table: LevelTable = {}
    with path.open(newline="", encoding="utf-8") as f:
        lines = f.readlines()
    while lines and lines[0].startswith("#"):
        lines.pop(0)
    reader = csv.DictReader(lines)
    if reader.fieldnames != COLUMNS:
        raise ValueError(f"{path}: columns {reader.fieldnames} != {COLUMNS}")
    for row in reader:
        d, q, o, level = (row[c] for c in COLUMNS[:4])
        if not (d and q and o):
            raise ValueError(f"{path}: empty id in row {row}")
        if level not in LEVEL_WEIGHTS:
            raise ValueError(f"{path}: unknown level {level!r} for {(d, q, o)}")
        options = table.setdefault((d, q), {})
        if o in options:
            raise ValueError(f"{path}: duplicate row {(d, q, o)}")
        options[o] = level
    return table


def normalise_levels(levels: dict[OptionId, str]) -> dict[OptionId, float]:
    """Level words of one (disease, question) -> probabilities summing to 1."""
    weights = {o: LEVEL_WEIGHTS[w] for o, w in levels.items() if o != NOT_SURE}
    if len(weights) < 2:
        raise ValueError(f"a question needs at least 2 real options, got {list(weights)}")
    total = math.fsum(weights.values())
    p = {o: round(w / total, ROUND_DP) for o, w in weights.items()}
    largest = max(p, key=lambda o: (p[o], o))  # same tie rule as knowledge/seed.py
    p[largest] += 1 - math.fsum(p.values())
    if NOT_SURE in levels:
        not_sure = 1 / len(levels)
        p = {o: v * (1 - not_sure) for o, v in p.items()}
        p[NOT_SURE] = not_sure
    return p


def load_question_stages(path: Path) -> dict[QuestionId, frozenset[Stage]]:
    """``id`` -> allowed stages, from a questions CSV with a ``stages`` column
    (stage names joined by ``;``).  A file without the column gives an empty map."""
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if "stages" not in (reader.fieldnames or []):
            return {}
        out: dict[QuestionId, frozenset[Stage]] = {}
        for row in reader:
            names = [s.strip() for s in row["stages"].split(";") if s.strip()]
            bad = [s for s in names if s not in STAGES]
            if bad:
                raise ValueError(f"{path}: {row['id']} has unknown stages {bad}")
            if names:
                out[row["id"]] = frozenset(names)  # type: ignore[arg-type]
    return out


class InMemoryKnowledgeRepo:
    """Read-only ``KnowledgeRepo``.  Everything is computed once, when loading.

    ``diseases()`` is class_names.json: all classes, not only those in the CSV,
    because the contract wants the CNN's class set.  Questions and options keep
    the order in which they first appear in the CSV.
    """

    def __init__(self, path: Path | str, questions_path: Path | str | None = None) -> None:
        levels = load_levels(Path(path))
        qpath = Path(questions_path) if questions_path else Path(path).with_name("questions.csv")
        self._stages = load_question_stages(qpath) if qpath.exists() else {}
        self._diseases = load_disease_ids()
        self._options: dict[QuestionId, list[OptionId]] = {}
        for (d, q), row in levels.items():
            if d not in self._diseases:
                raise UnknownDisease(f"unknown disease in {path}: {d!r}")
            known = self._options.setdefault(q, [])
            known.extend(o for o in row if o not in known)
        self._p: dict[tuple[DiseaseId, QuestionId], dict[OptionId, float]] = {}
        for (d, q), row in levels.items():
            missing = [o for o in self._options[q] if o not in row]
            if missing:
                raise ValueError(f"{path}: {(d, q)} has no row for options {missing}")
            self._p[d, q] = normalise_levels(row)
        self._train_prior = load_train_prior()
        self._context_table = load_context_table()
        self._weight_floor = float(load_stages_config()["weight_floor"])

    def diseases(self) -> Sequence[DiseaseId]:
        return list(self._diseases)

    def questions(self) -> Sequence[QuestionId]:
        return list(self._options)

    def options(self, question_id: QuestionId) -> Sequence[OptionId]:
        if question_id not in self._options:
            raise UnknownQuestion(question_id)
        return list(self._options[question_id])

    def likelihood(
        self, disease_id: DiseaseId, question_id: QuestionId, option_id: OptionId
    ) -> float:
        options = self.options(question_id)
        if option_id not in options:
            raise InvalidOption(f"{option_id!r} is not an option of {question_id!r}")
        if disease_id not in self._diseases:
            raise UnknownDisease(disease_id)
        row = self._p.get((disease_id, question_id))
        return 1 / len(options) if row is None else row[option_id]

    def question_stages(self, question_id: QuestionId) -> frozenset[Stage]:
        """G45: crop stages at which the question may be asked (all if not listed).
        Not part of the frozen ``KnowledgeRepo`` protocol; the engine uses it if present."""
        self.options(question_id)  # UnknownQuestion for an unknown id
        return self._stages.get(question_id, frozenset(STAGES))  # type: ignore[arg-type]

    def train_prior(self) -> dict[DiseaseId, float]:
        return dict(self._train_prior)

    def context_prior(
        self, stage: Stage, season: Season, variety: str | None
    ) -> dict[DiseaseId, float]:
        """Same table and floor as C1's ``context_prior``, for a known stage.
        ``variety`` has no effect: there is no variety data."""
        if stage not in STAGES:
            raise ValueError(f"unknown stage: {stage!r}")
        if season not in SEASONS:
            raise UnknownSeason(f"unknown season: {season!r}")
        floor = self._weight_floor
        raw = {
            d: max(self._context_table.get((d, stage, season), floor), floor)
            for d in self._diseases
        }
        total = math.fsum(raw.values())
        return {d: w / total for d, w in raw.items()}
