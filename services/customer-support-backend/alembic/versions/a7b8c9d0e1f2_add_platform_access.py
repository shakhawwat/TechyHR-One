"""add platform access

Revision ID: a7b8c9d0e1f2
Revises: f6a7b8c9d0e1
Create Date: 2026-08-19 00:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "a7b8c9d0e1f2"
down_revision: Union[str, Sequence[str], None] = "f6a7b8c9d0e1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


platform_access_role = postgresql.ENUM(
    "platform_admin",
    name="platform_access_role",
    create_type=False,
)


def upgrade() -> None:
    platform_access_role.create(op.get_bind(), checkfirst=True)
    op.create_table(
        "platform_access",
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "role",
            platform_access_role,
            nullable=False,
        ),
        sa.Column(
            "is_active",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.Column("granted_reason", sa.String(length=255), nullable=True),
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
            ["user_id"],
            ["users.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", name="uq_platform_access_user"),
    )
    op.create_index(
        op.f("ix_platform_access_is_active"),
        "platform_access",
        ["is_active"],
        unique=False,
    )
    op.create_index(
        op.f("ix_platform_access_role"),
        "platform_access",
        ["role"],
        unique=False,
    )
    op.create_index(
        op.f("ix_platform_access_user_id"),
        "platform_access",
        ["user_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_platform_access_user_id"), table_name="platform_access")
    op.drop_index(op.f("ix_platform_access_role"), table_name="platform_access")
    op.drop_index(op.f("ix_platform_access_is_active"), table_name="platform_access")
    op.drop_table("platform_access")
    platform_access_role.drop(op.get_bind(), checkfirst=True)
