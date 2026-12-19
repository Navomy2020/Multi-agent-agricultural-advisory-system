"""The ONLY place where the backend calls C's engine (``start`` and ``answer``).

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


_engine = KrishimitraEngine()
CONFIG = ei.EngineConfig()  # C's defaults, as in engine/README.md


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


__all__ = ["FieldContextError", "build_context", "engine_answer", "engine_start"]
