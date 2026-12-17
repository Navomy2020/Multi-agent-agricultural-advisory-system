"""G45: symptom questions carry the crop stages in which they may be asked.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-17

Adds enum crop_stage (same names as Stage in docs/contracts/engine_interface.py)
and column symptom_questions.stages. Existing rows get the default (all four
stages), so nothing already seeded is hidden from the engine.

Self-contained on purpose (does not import app.db.models), like 0001.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CROP_STAGES = ("seedling", "vegetative", "reproductive", "ripening")


def upgrade() -> None:
    crop_stage = postgresql.ENUM(*CROP_STAGES, name="crop_stage")
    crop_stage.create(op.get_bind())
    op.execute(
        "COMMENT ON TYPE crop_stage IS 'Rice growth stage; same names as Stage in engine_interface.py (G45).'"
    )
    op.add_column(
        "symptom_questions",
        sa.Column(
            "stages",
            postgresql.ARRAY(postgresql.ENUM(name="crop_stage", create_type=False)),
            nullable=False,
            server_default=sa.text("'{seedling,vegetative,reproductive,ripening}'::crop_stage[]"),
            comment="Crop stages in which the engine may ask this question (G45). Default: all four stages.",
        ),
    )


def downgrade() -> None:
    op.drop_column("symptom_questions", "stages")
    postgresql.ENUM(name="crop_stage").drop(op.get_bind())
