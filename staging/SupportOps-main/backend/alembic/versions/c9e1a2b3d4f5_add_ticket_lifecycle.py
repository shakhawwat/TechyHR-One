"""add ticket lifecycle

Revision ID: c9e1a2b3d4f5
Revises: b8d4f7a91c2e
Create Date: 2026-07-16 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "c9e1a2b3d4f5"
down_revision: Union[str, Sequence[str], None] = "b8d4f7a91c2e"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("ALTER TYPE ticket_status ADD VALUE IF NOT EXISTS 'triaged'")
    op.execute("ALTER TYPE ticket_status ADD VALUE IF NOT EXISTS 'assigned'")

    op.add_column(
        "tickets",
        sa.Column("reopened_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "tickets",
        sa.Column("resolution_code", sa.String(length=100), nullable=True),
    )
    op.add_column(
        "tickets",
        sa.Column("resolution_summary", sa.Text(), nullable=True),
    )
    op.add_column(
        "tickets",
        sa.Column("closure_reason", sa.String(length=100), nullable=True),
    )
    op.add_column(
        "tickets",
        sa.Column(
            "last_status_changed_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )
    op.create_index(
        op.f("ix_tickets_last_status_changed_at"),
        "tickets",
        ["last_status_changed_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_tickets_resolved_at"),
        "tickets",
        ["resolved_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_tickets_closed_at"),
        "tickets",
        ["closed_at"],
        unique=False,
    )

    op.drop_constraint(
        "ck_notifications_type",
        "notifications",
        type_="check",
    )
    op.create_check_constraint(
        "ck_notifications_type",
        "notifications",
        "notification_type IN "
        "('ticket_assigned', 'ticket_reassigned', "
        "'ticket_unassigned', 'approval_required', "
        "'supervisor_review_required', 'sla_warning', "
        "'sla_breached', 'automatic_assignment_failed', "
        "'capacity_override', 'ticket_waiting_for_customer', "
        "'ticket_waiting_for_approval', 'ticket_resolved', "
        "'ticket_closed', 'ticket_reopened')",
    )

    op.create_table(
        "ticket_lifecycle_events",
        sa.Column("ticket_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("from_status", sa.String(length=50), nullable=False),
        sa.Column("to_status", sa.String(length=50), nullable=False),
        sa.Column("event_type", sa.String(length=100), nullable=False),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("source", sa.String(length=50), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("resolution_code", sa.String(length=100), nullable=True),
        sa.Column("closure_reason", sa.String(length=100), nullable=True),
        sa.Column(
            "metadata_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.CheckConstraint(
            "event_type IN ('status_changed', 'triaged', 'assigned', "
            "'work_started', 'waiting_for_customer', "
            "'waiting_for_approval', 'resolved', 'closed', 'reopened', "
            "'automatic_transition', 'manual_transition', "
            "'transition_rejected')",
            name="ck_ticket_lifecycle_events_type",
        ),
        sa.CheckConstraint(
            "source IN ('manual', 'assignment', 'approval', "
            "'customer_message', 'agent_workflow', 'system')",
            name="ck_ticket_lifecycle_events_source",
        ),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            ["users.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["ticket_id"],
            ["tickets.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    for column in (
        "actor_user_id",
        "created_at",
        "event_type",
        "from_status",
        "source",
        "ticket_id",
        "to_status",
    ):
        op.create_index(
            op.f(f"ix_ticket_lifecycle_events_{column}"),
            "ticket_lifecycle_events",
            [column],
            unique=False,
        )


def downgrade() -> None:
    """Downgrade schema."""
    for column in (
        "to_status",
        "ticket_id",
        "source",
        "from_status",
        "event_type",
        "created_at",
        "actor_user_id",
    ):
        op.drop_index(
            op.f(f"ix_ticket_lifecycle_events_{column}"),
            table_name="ticket_lifecycle_events",
        )
    op.drop_table("ticket_lifecycle_events")

    op.drop_constraint(
        "ck_notifications_type",
        "notifications",
        type_="check",
    )
    op.create_check_constraint(
        "ck_notifications_type",
        "notifications",
        "notification_type IN "
        "('ticket_assigned', 'ticket_reassigned', "
        "'ticket_unassigned', 'approval_required', "
        "'supervisor_review_required', 'sla_warning', "
        "'sla_breached', 'automatic_assignment_failed', "
        "'capacity_override')",
    )

    op.drop_index(op.f("ix_tickets_closed_at"), table_name="tickets")
    op.drop_index(op.f("ix_tickets_resolved_at"), table_name="tickets")
    op.drop_index(
        op.f("ix_tickets_last_status_changed_at"),
        table_name="tickets",
    )
    op.drop_column("tickets", "last_status_changed_at")
    op.drop_column("tickets", "closure_reason")
    op.drop_column("tickets", "resolution_summary")
    op.drop_column("tickets", "resolution_code")
    op.drop_column("tickets", "reopened_at")
