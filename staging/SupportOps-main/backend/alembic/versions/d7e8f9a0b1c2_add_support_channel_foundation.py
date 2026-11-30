"""add support channel foundation

Revision ID: d7e8f9a0b1c2
Revises: c6d7e8f9a0b1
Create Date: 2026-08-24
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "d7e8f9a0b1c2"
down_revision: str | None = "c6d7e8f9a0b1"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


SUPPORT_CHANNEL_TYPE_ENUM = "support_channel_type"
SUPPORT_CHANNEL_STATUS_ENUM = "support_channel_status"


def upgrade() -> None:
    support_channel_type = postgresql.ENUM(
        "web_chat",
        "email",
        "whatsapp",
        "facebook_messenger",
        "instagram",
        "shopify",
        "api",
        "other",
        name=SUPPORT_CHANNEL_TYPE_ENUM,
    )
    support_channel_type.create(op.get_bind(), checkfirst=True)

    support_channel_status = postgresql.ENUM(
        "pending",
        "connected",
        "error",
        "disconnected",
        name=SUPPORT_CHANNEL_STATUS_ENUM,
    )
    support_channel_status.create(op.get_bind(), checkfirst=True)

    op.create_table(
        "support_channels",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "type",
            postgresql.ENUM(
                "web_chat",
                "email",
                "whatsapp",
                "facebook_messenger",
                "instagram",
                "shopify",
                "api",
                "other",
                name=SUPPORT_CHANNEL_TYPE_ENUM,
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("public_identifier", sa.String(length=64), nullable=False),
        sa.Column(
            "status",
            postgresql.ENUM(
                "pending",
                "connected",
                "error",
                "disconnected",
                name=SUPPORT_CHANNEL_STATUS_ENUM,
                create_type=False,
            ),
            nullable=False,
            server_default=sa.text("'pending'"),
        ),
        sa.Column(
            "is_primary",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "is_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column("external_account_id", sa.String(length=255), nullable=True),
        sa.Column("external_account_name", sa.String(length=255), nullable=True),
        sa.Column(
            "configuration",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("connected_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("disconnected_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_health_check_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "public_identifier",
            name="uq_support_channels_public_identifier",
        ),
    )
    op.create_index("ix_support_channels_tenant_id", "support_channels", ["tenant_id"])
    op.create_index("ix_support_channels_type", "support_channels", ["type"])
    op.create_index("ix_support_channels_status", "support_channels", ["status"])
    op.create_index("ix_support_channels_is_primary", "support_channels", ["is_primary"])
    op.create_index("ix_support_channels_is_enabled", "support_channels", ["is_enabled"])
    op.create_index(
        "ix_support_channels_public_identifier",
        "support_channels",
        ["public_identifier"],
        unique=True,
    )

    op.add_column(
        "conversations",
        sa.Column("support_channel_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_index(
        "ix_conversations_support_channel_id",
        "conversations",
        ["support_channel_id"],
    )
    op.create_foreign_key(
        "fk_conversations_support_channel_id_support_channels",
        "conversations",
        "support_channels",
        ["support_channel_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_conversations_support_channel_id_support_channels",
        "conversations",
        type_="foreignkey",
    )
    op.drop_index(
        "ix_conversations_support_channel_id",
        table_name="conversations",
    )
    op.drop_column("conversations", "support_channel_id")

    op.drop_index(
        "ix_support_channels_public_identifier",
        table_name="support_channels",
    )
    op.drop_index("ix_support_channels_is_enabled", table_name="support_channels")
    op.drop_index("ix_support_channels_is_primary", table_name="support_channels")
    op.drop_index("ix_support_channels_status", table_name="support_channels")
    op.drop_index("ix_support_channels_type", table_name="support_channels")
    op.drop_index("ix_support_channels_tenant_id", table_name="support_channels")
    op.drop_table("support_channels")

    postgresql.ENUM(
        "pending",
        "connected",
        "error",
        "disconnected",
        name=SUPPORT_CHANNEL_STATUS_ENUM,
    ).drop(op.get_bind(), checkfirst=True)
    postgresql.ENUM(
        "web_chat",
        "email",
        "whatsapp",
        "facebook_messenger",
        "instagram",
        "shopify",
        "api",
        "other",
        name=SUPPORT_CHANNEL_TYPE_ENUM,
    ).drop(op.get_bind(), checkfirst=True)
