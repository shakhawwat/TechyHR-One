"""add internal notifications

Revision ID: b8d4f7a91c2e
Revises: a7c3f9e8d2b1
Create Date: 2026-07-16 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "b8d4f7a91c2e"
down_revision: Union[str, Sequence[str], None] = "a7c3f9e8d2b1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "notifications",
        sa.Column("notification_type", sa.String(length=100), nullable=False),
        sa.Column("category", sa.String(length=50), nullable=False),
        sa.Column(
            "priority",
            sa.String(length=50),
            server_default="normal",
            nullable=False,
        ),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("ticket_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "assignment_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
        sa.Column(
            "approval_request_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
        sa.Column("queue_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("source_event_type", sa.String(length=100), nullable=True),
        sa.Column(
            "deduplication_key",
            sa.String(length=255),
            nullable=True,
        ),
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
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.CheckConstraint(
            "notification_type IN "
            "('ticket_assigned', 'ticket_reassigned', "
            "'ticket_unassigned', 'approval_required', "
            "'supervisor_review_required', 'sla_warning', "
            "'sla_breached', 'automatic_assignment_failed', "
            "'capacity_override')",
            name="ck_notifications_type",
        ),
        sa.CheckConstraint(
            "category IN ('assignment', 'approval', 'escalation', "
            "'sla', 'system')",
            name="ck_notifications_category",
        ),
        sa.CheckConstraint(
            "priority IN ('low', 'normal', 'high', 'urgent')",
            name="ck_notifications_priority",
        ),
        sa.ForeignKeyConstraint(
            ["approval_request_id"],
            ["approval_requests.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["assignment_id"],
            ["ticket_assignments.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["queue_id"],
            ["support_queues.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["ticket_id"],
            ["tickets.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    for column in (
        "approval_request_id",
        "assignment_id",
        "category",
        "created_at",
        "deduplication_key",
        "notification_type",
        "priority",
        "queue_id",
        "ticket_id",
    ):
        op.create_index(
            op.f(f"ix_notifications_{column}"),
            "notifications",
            [column],
            unique=column == "deduplication_key",
        )

    op.create_table(
        "notification_recipients",
        sa.Column(
            "notification_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("recipient_type", sa.String(length=50), nullable=False),
        sa.Column(
            "delivery_status",
            sa.String(length=50),
            server_default="pending",
            nullable=False,
        ),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "acknowledged_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column("dismissed_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.CheckConstraint(
            "recipient_type IN ('direct', 'queue_member', 'supervisor', "
            "'admin', 'assigned_agent')",
            name="ck_notification_recipients_type",
        ),
        sa.CheckConstraint(
            "delivery_status IN ('pending', 'delivered', 'failed', "
            "'suppressed')",
            name="ck_notification_recipients_delivery_status",
        ),
        sa.ForeignKeyConstraint(
            ["notification_id"],
            ["notifications.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "notification_id",
            "user_id",
            name="uq_notification_recipients_notification_user",
        ),
    )
    for column in (
        "acknowledged_at",
        "delivery_status",
        "dismissed_at",
        "notification_id",
        "read_at",
        "recipient_type",
        "user_id",
    ):
        op.create_index(
            op.f(f"ix_notification_recipients_{column}"),
            "notification_recipients",
            [column],
            unique=False,
        )
    op.create_index(
        "ix_notification_recipients_inbox_unread",
        "notification_recipients",
        ["user_id", "read_at", "dismissed_at", "delivery_status"],
        unique=False,
    )

    op.create_table(
        "notification_delivery_attempts",
        sa.Column(
            "notification_recipient_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column(
            "channel",
            sa.String(length=50),
            server_default="in_app",
            nullable=False,
        ),
        sa.Column(
            "attempt_number",
            sa.Integer(),
            server_default="1",
            nullable=False,
        ),
        sa.Column("status", sa.String(length=50), nullable=False),
        sa.Column("error_code", sa.String(length=100), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "attempted_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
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
            "channel IN ('in_app')",
            name="ck_notification_delivery_attempts_channel",
        ),
        sa.CheckConstraint(
            "status IN ('delivered', 'failed', 'suppressed')",
            name="ck_notification_delivery_attempts_status",
        ),
        sa.CheckConstraint(
            "attempt_number > 0",
            name="ck_notification_delivery_attempts_number_positive",
        ),
        sa.ForeignKeyConstraint(
            ["notification_recipient_id"],
            ["notification_recipients.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_notification_delivery_attempts_attempted_at"),
        "notification_delivery_attempts",
        ["attempted_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_notification_delivery_attempts_notification_recipient_id"),
        "notification_delivery_attempts",
        ["notification_recipient_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_notification_delivery_attempts_status"),
        "notification_delivery_attempts",
        ["status"],
        unique=False,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(
        op.f("ix_notification_delivery_attempts_status"),
        table_name="notification_delivery_attempts",
    )
    op.drop_index(
        op.f("ix_notification_delivery_attempts_notification_recipient_id"),
        table_name="notification_delivery_attempts",
    )
    op.drop_index(
        op.f("ix_notification_delivery_attempts_attempted_at"),
        table_name="notification_delivery_attempts",
    )
    op.drop_table("notification_delivery_attempts")

    op.drop_index(
        "ix_notification_recipients_inbox_unread",
        table_name="notification_recipients",
    )
    for column in (
        "user_id",
        "recipient_type",
        "read_at",
        "notification_id",
        "dismissed_at",
        "delivery_status",
        "acknowledged_at",
    ):
        op.drop_index(
            op.f(f"ix_notification_recipients_{column}"),
            table_name="notification_recipients",
        )
    op.drop_table("notification_recipients")

    for column in (
        "ticket_id",
        "queue_id",
        "priority",
        "notification_type",
        "deduplication_key",
        "created_at",
        "category",
        "assignment_id",
        "approval_request_id",
    ):
        op.drop_index(
            op.f(f"ix_notifications_{column}"),
            table_name="notifications",
        )
    op.drop_table("notifications")
