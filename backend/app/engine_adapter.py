"""The ONLY place where the backend calls C's engine (``start``, ``answer``
and ``followup``).

Why one door: C's engine does not store the crop stage inside ``EngineState``. Instead
``answer()`` takes an optional ``ctx=`` (the field's sowing date, season, variety, today)
and works out the stage from it (G45). If any caller forgot ``ctx=``, the engine would
silently stop filtering questions by crop stage and might ask a farmer with seedlings
about grains. So:

* ``engine_start`` and ``engine_answer`` ALWAYS build the context from the ``fields``
  table and ALWAYS pass it;
* no other module may import the engine's ``start``/``answer`` (``KrishimitraEngine``);
  ``tests/test_engine_adapter.py`` fails if one does.

The adapter does not commit and does not change the case's state: the caller stores
``step.state`` in ``cases.engine_state`` and moves the case with ``transition()``.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import yaml
from sqlalchemy.orm import Session

from app import engine_path  # noqa: F401  (must come before the "engine" imports)
from app.db.models import Case, Field
from app.engine_contract import engine_interface as ei
from app.knowledge.repo import PostgresKnowledgeRepo
from engine.context import SowingDateInFuture, SowingDateTooOld
from engine.engine import KrishimitraEngine, field_stage


class FieldContextError(Exception):
    """The field cannot give the engine a context. The API maps it to HTTP 422.

    ``kind`` is ``missing`` (no sowing date / season), ``future`` (sowing date after
    today) or ``too_old`` (more days after sowing than the engine accepts).
    """

    def __init__(self, field: str, kind: str) -> None:
        super().__init__(f"field context: {field} is {kind}")
        self.field = field
        self.kind = kind


CONFIG_PATH = Path(__file__).with_name("engine_config.yaml")
_THRESHOLDS = ("confirm_threshold", "max_questions", "ood_max_prob", "min_info_gain_bits")


def load_config(path: Path = CONFIG_PATH) -> ei.EngineConfig:
    """The engine's thresholds from ``engine_config.yaml`` (never from numbers in the code).

    Keys not listed in the file keep C's defaults from ``EngineConfig``. An unknown key, a
    missing file or an impossible value stops the server at start-up with a clear message:
    better than silently running with the wrong threshold.
    """
    values = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    unknown = set(values) - set(_THRESHOLDS)
    if unknown:
        raise ValueError(f"{path.name}: unknown keys {sorted(unknown)}; allowed: {list(_THRESHOLDS)}")
    cfg = ei.EngineConfig(**values)
    if not 0 < cfg.confirm_threshold <= 1:
        raise ValueError(f"{path.name}: confirm_threshold must be in (0, 1]")
    if not 0 < cfg.max_questions <= 3:  # cases.questions_asked is CHECK 0..3
        raise ValueError(f"{path.name}: max_questions must be 1, 2 or 3")
    if not 0 <= cfg.ood_max_prob < 1 or cfg.min_info_gain_bits < 0:
        raise ValueError(f"{path.name}: ood_max_prob must be in [0, 1) and min_info_gain_bits >= 0")
    return cfg


_engine = KrishimitraEngine()
CONFIG = load_config()
# C's follow-up rules (C6, engine/followup.py). A name of its own so tests can swap in the stub's.
_followup = _engine.followup


def build_context(field: Field, today: date | None = None) -> ei.Context:
    """The engine's context from the ``fields`` row (sowing_date, season, variety)."""
    if field.sowing_date is None:
        raise FieldContextError("sowing_date", "missing")
    if field.season is None:
        raise FieldContextError("season", "missing")
    ctx = ei.Context(
        sowing_date=field.sowing_date,
        season=str(field.season),  # SeasonCode is a StrEnum; the engine wants the plain string
        variety=field.variety,
        today=today or date.today(),
    )
    try:
        field_stage(ctx)  # same rules as the engine; fails early with a clear reason
    except SowingDateInFuture as exc:
        raise FieldContextError("sowing_date", "future") from exc
    except SowingDateTooOld as exc:
        raise FieldContextError("sowing_date", "too_old") from exc
    return ctx


def _field_of(session: Session, case: Case) -> Field:
    field = session.get(Field, case.field_id)
    if field is None:  # cannot happen: cases.field_id is a foreign key
        raise LookupError(f"case {case.id}: field {case.field_id} not found")
    return field


def engine_start(
    session: Session, case: Case, cnn: ei.CnnOutput, today: date | None = None
) -> ei.NextStep:
    """Begin the case from the CNN result (``cnn.probs`` already temperature-scaled)."""
    ctx = build_context(_field_of(session, case), today)
    return _engine.start(cnn, ctx, PostgresKnowledgeRepo(session), CONFIG)


def engine_answer(
    session: Session,
    case: Case,
    question_id: str,
    option_id: str,
    today: date | None = None,
) -> ei.NextStep:
    """Record the farmer's answer for the case's stored engine state."""
    if case.engine_state is None:
        raise ValueError(f"case {case.id} has no engine_state")
    state = ei.EngineState.from_dict(case.engine_state)
    ctx = build_context(_field_of(session, case), today)
    return _engine.answer(state, question_id, option_id, PostgresKnowledgeRepo(session), CONFIG, ctx=ctx)


def engine_followup(inp: ei.FollowupInput) -> ei.FollowupResult:
    """Check-in answers -> status and action. Needs no field context: the rules only look
    at the answers. Raises ValueError for a day or percent the engine does not accept."""
    return _followup(inp, CONFIG)


__all__ = [
    "CONFIG", "FieldContextError", "build_context", "engine_answer", "engine_followup", "engine_start",
    "load_config",
]
