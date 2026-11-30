"""add ai agent and handoff control plane

Revision ID: e8f9a0b1c2d3
Revises: d7e8f9a0b1c2
Create Date: 2026-08-24
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "e8f9a0b1c2d3"
down_revision: str | None = "d7e8f9a0b1c2"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


AI_AUTONOMY_LEVEL_ENUM = "ai_autonomy_level"


def upgrade() -> None:
    ai_autonomy_level = postgresql.ENUM(
        "suggest_only",
        "draft",
        "approval_gated",
        "autonomous",
        name=AI_AUTONOMY_LEVEL_ENUM,
    )
    ai_autonomy_level.create(op.get_bind(), checkfirst=True)

    op.create_table(
        "workspace_ai_settings",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "display_name",
            sa.String(length=120),
            nullable=False,
            server_default="SupGent AI",
        ),
        sa.Column(
            "enabled_for_new_conversations",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column(
            "default_autonomy_level",
            postgresql.ENUM(
                "suggest_only",
                "draft",
                "approval_gated",
                "autonomous",
                name=AI_AUTONOMY_LEVEL_ENUM,
                create_type=False,
            ),
            nullable=False,
            server_default="approval_gated",
        ),
        sa.Column(
            "tone",
            sa.String(length=80),
            nullable=False,
            server_default="professional",
        ),
        sa.Column(
            "primary_language",
            sa.String(length=40),
            nullable=False,
            server_default="English",
        ),
        sa.Column(
            "response_style",
            sa.String(length=80),
            nullable=False,
            server_default="concise",
        ),
        sa.Column(
            "require_citations_when_available",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column(
            "max_tool_iterations",
            sa.Integer(),
            nullable=False,
            server_default="5",
        ),
        sa.Column(
            "max_runtime_seconds",
            sa.Integer(),
            nullable=False,
            server_default="60",
        ),
        sa.Column(
            "allow_proactive_messages",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "master_ai_state_acknowledged_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column("configured_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.UniqueConstraint("tenant_id"),
    )
    op.create_index(
        "ix_workspace_ai_settings_tenant_id",
        "workspace_ai_settings",
        ["tenant_id"],
    )
    op.create_index(
        "ix_workspace_ai_settings_default_autonomy_level",
        "workspace_ai_settings",
        ["default_autonomy_level"],
    )
    op.create_index(
        "ix_workspace_ai_settings_configured_at",
        "workspace_ai_settings",
        ["configured_at"],
    )

    op.create_table(
        "workspace_ai_action_policies",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("action_type", sa.String(length=100), nullable=False),
        sa.Column(
            "autonomy_level",
            postgresql.ENUM(
                "suggest_only",
                "draft",
                "approval_gated",
                "autonomous",
                name=AI_AUTONOMY_LEVEL_ENUM,
                create_type=False,
            ),
            nullable=False,
            server_default="approval_gated",
        ),
        sa.Column(
            "is_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column(
            "approval_required",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column("approval_threshold", sa.Numeric(5, 4), nullable=True),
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
            "tenant_id",
            "action_type",
            name="uq_workspace_ai_action_policies_tenant_action",
        ),
    )
    op.create_index(
        "ix_workspace_ai_action_policies_tenant_id",
        "workspace_ai_action_policies",
        ["tenant_id"],
    )
    op.create_index(
        "ix_workspace_ai_action_policies_action_type",
        "workspace_ai_action_policies",
        ["action_type"],
    )
    op.create_index(
        "ix_workspace_ai_action_policies_autonomy_level",
        "workspace_ai_action_policies",
        ["autonomy_level"],
    )

    op.create_table(
        "handoff_policies",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column(
            "handoff_on_customer_request",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column(
            "handoff_on_tool_failure",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column(
            "handoff_on_ai_error",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column(
            "handoff_on_approval_required",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column(
            "low_confidence_threshold",
            sa.Numeric(5, 4),
            nullable=False,
            server_default="0.65",
        ),
        sa.Column("default_queue_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("configured_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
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
        sa.ForeignKeyConstraint(
            ["default_queue_id"],
            ["support_queues.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id"),
    )
    op.create_index(
        "ix_handoff_policies_tenant_id",
        "handoff_policies",
        ["tenant_id"],
    )
    op.create_index(
        "ix_handoff_policies_default_queue_id",
        "handoff_policies",
        ["default_queue_id"],
    )
    op.create_index(
        "ix_handoff_policies_configured_at",
        "handoff_policies",
        ["configured_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_handoff_policies_configured_at", table_name="handoff_policies")
    op.drop_index("ix_handoff_policies_default_queue_id", table_name="handoff_policies")
    op.drop_index("ix_handoff_policies_tenant_id", table_name="handoff_policies")
    op.drop_table("handoff_policies")

    op.drop_index(
        "ix_workspace_ai_action_policies_autonomy_level",
        table_name="workspace_ai_action_policies",
    )
    op.drop_index(
        "ix_workspace_ai_action_policies_action_type",
        table_name="workspace_ai_action_policies",
    )
    op.drop_index(
        "ix_workspace_ai_action_policies_tenant_id",
        table_name="workspace_ai_action_policies",
    )
    op.drop_table("workspace_ai_action_policies")

    op.drop_index(
        "ix_workspace_ai_settings_configured_at",
        table_name="workspace_ai_settings",
    )
    op.drop_index(
        "ix_workspace_ai_settings_default_autonomy_level",
        table_name="workspace_ai_settings",
    )
    op.drop_index(
        "ix_workspace_ai_settings_tenant_id",
        table_name="workspace_ai_settings",
    )
    op.drop_table("workspace_ai_settings")

    postgresql.ENUM(
        "suggest_only",
        "draft",
        "approval_gated",
        "autonomous",
        name=AI_AUTONOMY_LEVEL_ENUM,
    ).drop(op.get_bind(), checkfirst=True)
