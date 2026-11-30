"""add action executions

Revision ID: a0b1c2d3e4f6
Revises: f9a0b1c2d3e4
Create Date: 2026-08-24
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "a0b1c2d3e4f6"
down_revision: str | None = "f9a0b1c2d3e4"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


STATUS_ENUM = "action_execution_status"


def upgrade() -> None:
    status_enum = postgresql.ENUM(
        "planned",
        "running",
        "waiting_approval",
        "waiting_human",
        "completed",
        "failed",
        "blocked",
        "cancelled",
        name=STATUS_ENUM,
    )
    status_enum.create(op.get_bind(), checkfirst=True)

    op.create_table(
        "action_executions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("agent_run_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("agent_step_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("ticket_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("tool_name", sa.String(length=100), nullable=False),
        sa.Column("action_type", sa.String(length=100), nullable=False),
        sa.Column(
            "status",
            postgresql.ENUM(
                "planned",
                "running",
                "waiting_approval",
                "waiting_human",
                "completed",
                "failed",
                "blocked",
                "cancelled",
                name=STATUS_ENUM,
                create_type=False,
            ),
            server_default="planned",
            nullable=False,
        ),
        sa.Column("idempotency_key", sa.String(length=160), nullable=False),
        sa.Column(
            "input_snapshot",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "result_snapshot",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "requires_approval",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column(
            "approval_request_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
        sa.Column(
            "handoff_required",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column("handoff_reason", sa.String(length=120), nullable=True),
        sa.Column(
            "attempt_count",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column("last_error_code", sa.String(length=80), nullable=True),
        sa.Column("last_error_message_safe", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["agent_run_id"], ["agent_runs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["agent_step_id"], ["agent_steps.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["approval_request_id"], ["approval_requests.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["ticket_id"], ["tickets.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "tenant_id",
            "idempotency_key",
            name="uq_action_executions_tenant_idempotency_key",
        ),
    )
    op.create_index(
        "ix_action_executions_tenant_created_at",
        "action_executions",
        ["tenant_id", "created_at"],
    )
    op.create_index(
        "ix_action_executions_tenant_status",
        "action_executions",
        ["tenant_id", "status"],
    )
    for column in (
        "tenant_id",
        "agent_run_id",
        "agent_step_id",
        "conversation_id",
        "ticket_id",
        "tool_name",
        "action_type",
        "status",
        "approval_request_id",
    ):
        op.create_index(
            f"ix_action_executions_{column}",
            "action_executions",
            [column],
        )


def downgrade() -> None:
    for column in (
        "approval_request_id",
        "status",
        "action_type",
        "tool_name",
        "ticket_id",
        "conversation_id",
        "agent_step_id",
        "agent_run_id",
        "tenant_id",
    ):
        op.drop_index(
            f"ix_action_executions_{column}",
            table_name="action_executions",
        )
    op.drop_index(
        "ix_action_executions_tenant_status",
        table_name="action_executions",
    )
    op.drop_index(
        "ix_action_executions_tenant_created_at",
        table_name="action_executions",
    )
    op.drop_table("action_executions")
    postgresql.ENUM(name=STATUS_ENUM).drop(op.get_bind(), checkfirst=True)
