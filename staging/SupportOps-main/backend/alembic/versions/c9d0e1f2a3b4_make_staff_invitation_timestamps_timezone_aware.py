"""make staff invitation timestamps timezone aware

Revision ID: c9d0e1f2a3b4
Revises: b8c9d0e1f2a3
Create Date: 2026-08-20 03:16:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c9d0e1f2a3b4"
down_revision: Union[str, Sequence[str], None] = "b8c9d0e1f2a3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    for column_name in ("expires_at", "accepted_at", "revoked_at"):
        op.alter_column(
            "staff_invitations",
            column_name,
            existing_type=sa.DateTime(timezone=False),
            type_=sa.DateTime(timezone=True),
            postgresql_using=f"{column_name} AT TIME ZONE 'UTC'",
            existing_nullable=(column_name != "expires_at"),
        )


def downgrade() -> None:
    for column_name in ("expires_at", "accepted_at", "revoked_at"):
        op.alter_column(
            "staff_invitations",
            column_name,
            existing_type=sa.DateTime(timezone=True),
            type_=sa.DateTime(timezone=False),
            postgresql_using=f"{column_name} AT TIME ZONE 'UTC'",
            existing_nullable=(column_name != "expires_at"),
        )
