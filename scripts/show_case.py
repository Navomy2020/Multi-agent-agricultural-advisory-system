"""Print one case: where it stands, its history, photos and plan.

Run from the repository root (database up, .env filled in):

    .venv/Scripts/python scripts/show_case.py <case_id>     # Windows
    .venv/bin/python scripts/show_case.py <case_id>         # Linux / macOS
"""

import json
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.cases.history import get_case_history
from app.cases.state_machine import CaseNotFound
from app.db.models import Case, CaseImage, Plan
from app.db.session import get_session
from sqlalchemy import select


def main(argv: list[str]) -> int:
    try:
        case_id = uuid.UUID(argv[1])
    except (IndexError, ValueError):
        print("usage: show_case.py <case_id>   (a UUID, for example from the diagnose reply)", file=sys.stderr)
        return 2
    try:
        history = get_case_history(case_id)
    except CaseNotFound:
        print(f"no case {case_id}", file=sys.stderr)
        return 1

    with get_session() as session:
        case = session.get(Case, case_id)
        images = session.scalars(select(CaseImage).where(CaseImage.case_id == case_id).order_by(CaseImage.created_at))
        plans = session.scalars(select(Plan).where(Plan.case_id == case_id).order_by(Plan.created_at))

        print(f"case {case.id}")
        print(f"field {case.field_id}")
        print(f"state {case.state.value}   diagnosis {case.diagnosis or '-'}   questions asked {case.questions_asked}")
        print("\nhistory")
        for entry in history:
            print(f"  {entry.time:%Y-%m-%d %H:%M:%S}  {entry.type:<12} {json.dumps(entry.payload)}")
        print("\nphotos")
        for image in images:
            print(f"  {image.kind.value:<10} {image.width}x{image.height}  {image.storage_key}")
        print("\nplans")
        for plan in plans:
            print(f"  {plan.id}  {plan.plan['disease_id']}  next check {plan.next_check_date}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
