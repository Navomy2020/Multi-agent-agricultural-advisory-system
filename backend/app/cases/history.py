"""Read a case's history: its case_events rows, oldest first, in a short form.

There is no API endpoint for this (openapi.yaml has none). It is used by the tests and by
scripts/show_case.py (for the report and demos).
"""

import uuid
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.cases.state_machine import CaseNotFound
from app.db.models import Case, CaseEvent
from app.db.session import get_session


@dataclass(frozen=True)
class HistoryEntry:
    time: datetime  # events written by one request share the same time
    type: str  # "transition", "gate_result", "prediction", "question", "answer", "plan", ...
    payload: dict[str, Any]  # shortened, see short()


def short(value: Any) -> Any:
    """Make a payload readable: no empty values, 3 decimals, long hashes cut to 8 characters."""
    if isinstance(value, dict):
        return {k: v[:8] if k == "sha256" else short(v) for k, v in value.items() if v is not None}
    if isinstance(value, list):
        return [short(v) for v in value]
    if isinstance(value, float):
        return round(value, 3)
    return value


def get_case_history(
    case_id: uuid.UUID, scope: Callable[[], AbstractContextManager[Session]] = get_session
) -> list[HistoryEntry]:
    """All events of one case in the order they were written. Raises CaseNotFound.
    ``scope`` is only there so tests can point at their own database."""
    with scope() as session:
        if session.get(Case, case_id) is None:
            raise CaseNotFound(case_id)
        rows = session.scalars(select(CaseEvent).where(CaseEvent.case_id == case_id).order_by(CaseEvent.id))
        return [HistoryEntry(r.ts, r.type.value, short(r.payload)) for r in rows]
