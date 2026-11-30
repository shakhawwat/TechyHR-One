"""add ticket queue entries

Revision ID: cd34e5f6a7b8
Revises: bb23d4e5f6a7
Create Date: 2026-08-11 00:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision: str = "cd34e5f6a7b8"
down_revision: Union[str, None] = "bb23d4e5f6a7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "ticket_queue_entries",
        sa.Column("ticket_id", sa.UUID(), nullable=False),
        sa.Column("queue_id", sa.UUID(), nullable=False),
        sa.Column("status", sa.String(length=50), server_default="waiting", nullable=False),
        sa.Column("required_support_role", sa.String(length=100), nullable=True),
        sa.Column("priority_rank", sa.Integer(), server_default="2", nullable=False),
        sa.Column("sla_risk_rank", sa.Integer(), server_default="0", nullable=False),
        sa.Column("scheduling_reason", sa.Text(), nullable=True),
        sa.Column("assignment_method", sa.String(length=50), server_default="automatic_queue", nullable=False),
        sa.Column("metadata_json", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("entered_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status IN ('waiting', 'assigned', 'cancelled')", name="ck_ticket_queue_entries_status"),
        sa.ForeignKeyConstraint(["queue_id"], ["support_queues.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["ticket_id"], ["tickets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ticket_queue_entries_queue_id", "ticket_queue_entries", ["queue_id"])
    op.create_index("ix_ticket_queue_entries_sla_risk_rank", "ticket_queue_entries", ["sla_risk_rank"])
    op.create_index("ix_ticket_queue_entries_status", "ticket_queue_entries", ["status"])
    op.create_index("ix_ticket_queue_entries_ticket_id", "ticket_queue_entries", ["ticket_id"])
    op.create_index(
        "ix_ticket_queue_entries_waiting_order",
        "ticket_queue_entries",
        ["queue_id", "status", "priority_rank", "sla_risk_rank", "entered_at", "ticket_id"],
    )
    op.create_index(
        "uq_ticket_queue_entries_one_waiting_ticket",
        "ticket_queue_entries",
        ["ticket_id"],
        unique=True,
        postgresql_where=sa.text("status = 'waiting'"),
    )
    op.drop_constraint(
        "ck_ticket_assignment_events_type",
        "ticket_assignment_events",
        type_="check",
    )
    op.create_check_constraint(
        "ck_ticket_assignment_events_type",
        "ticket_assignment_events",
        "event_type IN ('assigned', 'reassigned', 'unassigned', 'queue_enqueued', 'queue_assignment_failed', 'automatic_assignment_failed', 'capacity_override', 'supervisor_override')",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_ticket_assignment_events_type",
        "ticket_assignment_events",
        type_="check",
    )
    op.create_check_constraint(
        "ck_ticket_assignment_events_type",
        "ticket_assignment_events",
        "event_type IN ('assigned', 'reassigned', 'unassigned', 'automatic_assignment_failed', 'capacity_override', 'supervisor_override')",
    )
    op.drop_index("uq_ticket_queue_entries_one_waiting_ticket", table_name="ticket_queue_entries")
    op.drop_index("ix_ticket_queue_entries_waiting_order", table_name="ticket_queue_entries")
    op.drop_index("ix_ticket_queue_entries_ticket_id", table_name="ticket_queue_entries")
    op.drop_index("ix_ticket_queue_entries_status", table_name="ticket_queue_entries")
    op.drop_index("ix_ticket_queue_entries_sla_risk_rank", table_name="ticket_queue_entries")
    op.drop_index("ix_ticket_queue_entries_queue_id", table_name="ticket_queue_entries")
    op.drop_table("ticket_queue_entries")
