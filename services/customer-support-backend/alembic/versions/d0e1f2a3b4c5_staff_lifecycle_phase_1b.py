"""staff lifecycle phase 1b

Revision ID: d0e1f2a3b4c5
Revises: c9d0e1f2a3b4
Create Date: 2026-08-22 09:30:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "d0e1f2a3b4c5"
down_revision: Union[str, Sequence[str], None] = "c9d0e1f2a3b4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "staff_invitations",
        sa.Column(
            "delivery_status",
            sa.String(length=32),
            server_default="not_attempted",
            nullable=False,
        ),
    )
    op.add_column(
        "staff_invitations",
        sa.Column("delivery_error", sa.Text(), nullable=True),
    )
    op.add_column(
        "staff_invitations",
        sa.Column("delivery_attempted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "staff_invitations",
        sa.Column("reissued_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "staff_invitations",
        sa.Column(
            "provisioning_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
    )
    op.create_index(
        op.f("ix_staff_invitations_delivery_status"),
        "staff_invitations",
        ["delivery_status"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_staff_invitations_delivery_status"),
        table_name="staff_invitations",
    )
    op.drop_column("staff_invitations", "provisioning_json")
    op.drop_column("staff_invitations", "reissued_at")
    op.drop_column("staff_invitations", "delivery_attempted_at")
    op.drop_column("staff_invitations", "delivery_error")
    op.drop_column("staff_invitations", "delivery_status")
