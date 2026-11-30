"""add staff invitations

Revision ID: b8c9d0e1f2a3
Revises: a7b8c9d0e1f2
Create Date: 2026-08-20 03:10:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "b8c9d0e1f2a3"
down_revision: Union[str, Sequence[str], None] = "a7b8c9d0e1f2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "staff_invitations",
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("invited_email", sa.String(length=320), nullable=False),
        sa.Column("intended_role", sa.String(length=32), nullable=False),
        sa.Column("invited_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "status",
            sa.String(length=32),
            server_default="pending",
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("accepted_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenants.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["invited_by_user_id"], ["users.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["accepted_by_user_id"], ["users.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash", name="uq_staff_invitations_token_hash"),
    )
    op.create_index(
        op.f("ix_staff_invitations_tenant_id"),
        "staff_invitations",
        ["tenant_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_staff_invitations_invited_email"),
        "staff_invitations",
        ["invited_email"],
        unique=False,
    )
    op.create_index(
        op.f("ix_staff_invitations_intended_role"),
        "staff_invitations",
        ["intended_role"],
        unique=False,
    )
    op.create_index(
        op.f("ix_staff_invitations_invited_by_user_id"),
        "staff_invitations",
        ["invited_by_user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_staff_invitations_token_hash"),
        "staff_invitations",
        ["token_hash"],
        unique=True,
    )
    op.create_index(
        op.f("ix_staff_invitations_status"),
        "staff_invitations",
        ["status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_staff_invitations_expires_at"),
        "staff_invitations",
        ["expires_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_staff_invitations_accepted_by_user_id"),
        "staff_invitations",
        ["accepted_by_user_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_staff_invitations_accepted_by_user_id"),
        table_name="staff_invitations",
    )
    op.drop_index(
        op.f("ix_staff_invitations_expires_at"),
        table_name="staff_invitations",
    )
    op.drop_index(
        op.f("ix_staff_invitations_status"),
        table_name="staff_invitations",
    )
    op.drop_index(
        op.f("ix_staff_invitations_token_hash"),
        table_name="staff_invitations",
    )
    op.drop_index(
        op.f("ix_staff_invitations_invited_by_user_id"),
        table_name="staff_invitations",
    )
    op.drop_index(
        op.f("ix_staff_invitations_intended_role"),
        table_name="staff_invitations",
    )
    op.drop_index(
        op.f("ix_staff_invitations_invited_email"),
        table_name="staff_invitations",
    )
    op.drop_index(
        op.f("ix_staff_invitations_tenant_id"),
        table_name="staff_invitations",
    )
    op.drop_table("staff_invitations")
