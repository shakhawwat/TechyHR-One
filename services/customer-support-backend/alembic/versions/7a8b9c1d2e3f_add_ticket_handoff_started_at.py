"""add ticket handoff_started_at

Revision ID: 7a8b9c1d2e3f
Revises: 15f4c2a9d8b7
Create Date: 2026-07-23 03:20:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "7a8b9c1d2e3f"
down_revision: Union[str, Sequence[str], None] = "15f4c2a9d8b7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "tickets",
        sa.Column("handoff_started_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("tickets", "handoff_started_at")
