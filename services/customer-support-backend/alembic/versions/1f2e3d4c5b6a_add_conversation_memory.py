"""add conversation memory

Revision ID: 1f2e3d4c5b6a
Revises: c9e1a2b3d4f5
Create Date: 2026-07-16 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "1f2e3d4c5b6a"
down_revision: Union[str, Sequence[str], None] = "c9e1a2b3d4f5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "conversation_summaries",
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("ticket_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("summary_version", sa.Integer(), nullable=False),
        sa.Column("summary_text", sa.Text(), nullable=False),
        sa.Column("customer_request_summary", sa.Text(), nullable=False),
        sa.Column("support_response_summary", sa.Text(), nullable=False),
        sa.Column(
            "open_questions",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "confirmed_facts_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "unverified_claims_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "recommended_next_actions_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("message_count", sa.Integer(), nullable=False),
        sa.Column("last_message_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("last_message_created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "generated_by",
            sa.String(length=50),
            server_default="deterministic",
            nullable=False,
        ),
        sa.Column(
            "generator_version",
            sa.String(length=50),
            server_default="deterministic-v1",
            nullable=False,
        ),
        sa.Column("is_current", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("invalidated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("invalidation_reason", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["last_message_id"], ["messages.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["ticket_id"], ["tickets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    for column in (
        "conversation_id",
        "ticket_id",
        "is_current",
        "created_at",
        "expires_at",
        "last_message_id",
    ):
        op.create_index(
            op.f(f"ix_conversation_summaries_{column}"),
            "conversation_summaries",
            [column],
            unique=False,
        )
    op.create_index(
        "uq_conversation_summaries_current",
        "conversation_summaries",
        ["conversation_id"],
        unique=True,
        postgresql_where=sa.text("is_current = true"),
    )

    op.create_table(
        "customer_support_memories",
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("memory_type", sa.String(length=100), nullable=False),
        sa.Column("memory_key", sa.String(length=200), nullable=False),
        sa.Column(
            "memory_value_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("confidence", sa.Numeric(precision=4, scale=2), server_default="1.00", nullable=False),
        sa.Column("source_type", sa.String(length=100), nullable=False),
        sa.Column("source_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("is_verified", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("valid_from", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("invalidated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("invalidation_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(["customer_id"], ["customers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    for column in (
        "customer_id",
        "memory_type",
        "expires_at",
        "invalidated_at",
        "is_verified",
    ):
        op.create_index(
            op.f(f"ix_customer_support_memories_{column}"),
            "customer_support_memories",
            [column],
            unique=False,
        )
    op.create_index(
        "uq_customer_support_memories_active_key",
        "customer_support_memories",
        ["customer_id", "memory_type", "memory_key"],
        unique=True,
        postgresql_where=sa.text("invalidated_at IS NULL"),
    )

    op.create_table(
        "memory_evidence_references",
        sa.Column("memory_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("conversation_summary_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("ticket_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("message_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("agent_run_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("approval_request_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("evidence_type", sa.String(length=100), nullable=False),
        sa.Column("evidence_label", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(["agent_run_id"], ["agent_runs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["approval_request_id"], ["approval_requests.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["conversation_summary_id"], ["conversation_summaries.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["memory_id"], ["customer_support_memories.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["message_id"], ["messages.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["ticket_id"], ["tickets.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    for column in (
        "memory_id",
        "conversation_summary_id",
        "ticket_id",
        "conversation_id",
        "message_id",
        "agent_run_id",
        "approval_request_id",
    ):
        op.create_index(
            op.f(f"ix_memory_evidence_references_{column}"),
            "memory_evidence_references",
            [column],
            unique=False,
        )

    op.create_table(
        "memory_generation_events",
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("ticket_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("event_type", sa.String(length=100), nullable=False),
        sa.Column("generator", sa.String(length=50), server_default="deterministic", nullable=False),
        sa.Column("generator_version", sa.String(length=50), server_default="deterministic-v1", nullable=False),
        sa.Column("input_message_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("summaries_created", sa.Integer(), server_default="0", nullable=False),
        sa.Column("memories_created", sa.Integer(), server_default="0", nullable=False),
        sa.Column("memories_invalidated", sa.Integer(), server_default="0", nullable=False),
        sa.Column("redactions_applied", sa.Integer(), server_default="0", nullable=False),
        sa.Column("metadata_json", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["customer_id"], ["customers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["ticket_id"], ["tickets.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    for column in ("customer_id", "ticket_id", "conversation_id", "event_type", "created_at"):
        op.create_index(
            op.f(f"ix_memory_generation_events_{column}"),
            "memory_generation_events",
            [column],
            unique=False,
        )


def downgrade() -> None:
    """Downgrade schema."""
    for column in ("created_at", "event_type", "conversation_id", "ticket_id", "customer_id"):
        op.drop_index(
            op.f(f"ix_memory_generation_events_{column}"),
            table_name="memory_generation_events",
        )
    op.drop_table("memory_generation_events")

    for column in (
        "approval_request_id",
        "agent_run_id",
        "message_id",
        "conversation_id",
        "ticket_id",
        "conversation_summary_id",
        "memory_id",
    ):
        op.drop_index(
            op.f(f"ix_memory_evidence_references_{column}"),
            table_name="memory_evidence_references",
        )
    op.drop_table("memory_evidence_references")

    op.drop_index("uq_customer_support_memories_active_key", table_name="customer_support_memories")
    for column in ("is_verified", "invalidated_at", "expires_at", "memory_type", "customer_id"):
        op.drop_index(
            op.f(f"ix_customer_support_memories_{column}"),
            table_name="customer_support_memories",
        )
    op.drop_table("customer_support_memories")

    op.drop_index("uq_conversation_summaries_current", table_name="conversation_summaries")
    for column in (
        "last_message_id",
        "expires_at",
        "created_at",
        "is_current",
        "ticket_id",
        "conversation_id",
    ):
        op.drop_index(
            op.f(f"ix_conversation_summaries_{column}"),
            table_name="conversation_summaries",
        )
    op.drop_table("conversation_summaries")
