"""ticket foundation and ticket attachments

Revision ID: aa12c3d4e5f6
Revises: 9f1a2b3c4d5e
Create Date: 2026-08-10 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "aa12c3d4e5f6"
down_revision: Union[str, Sequence[str], None] = "9f1a2b3c4d5e"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("tickets", sa.Column("order_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("tickets", sa.Column("description", sa.Text(), nullable=True))
    op.add_column("tickets", sa.Column("customer_facing_summary", sa.Text(), nullable=True))
    op.add_column("tickets", sa.Column("internal_ai_summary", sa.Text(), nullable=True))
    op.add_column("tickets", sa.Column("subcategory", sa.String(length=100), nullable=True))
    op.add_column("tickets", sa.Column("required_support_role", sa.String(length=100), nullable=True))
    op.add_column("tickets", sa.Column("assignment_method", sa.String(length=50), nullable=True))
    op.add_column("tickets", sa.Column("sla_due_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("tickets", sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("tickets", sa.Column("first_response_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "tickets",
        sa.Column(
            "feedback_state",
            sa.String(length=50),
            server_default="not_requested",
            nullable=False,
        ),
    )
    op.add_column(
        "tickets",
        sa.Column(
            "created_by_source",
            sa.String(length=50),
            server_default="manual",
            nullable=False,
        ),
    )
    op.create_foreign_key(
        "fk_tickets_order_id_orders",
        "tickets",
        "orders",
        ["order_id"],
        ["id"],
        ondelete="SET NULL",
    )
    for column in (
        "order_id",
        "subcategory",
        "required_support_role",
        "sla_due_at",
        "assigned_at",
        "first_response_at",
        "feedback_state",
        "created_by_source",
    ):
        op.create_index(op.f(f"ix_tickets_{column}"), "tickets", [column], unique=False)

    op.create_table(
        "ticket_attachments",
        sa.Column("ticket_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("message_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("source_message_attachment_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("uploaded_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("storage_key", sa.String(length=1024), nullable=False),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("content_type", sa.String(length=100), nullable=False),
        sa.Column("file_size_bytes", sa.Integer(), nullable=False),
        sa.Column(
            "visibility",
            sa.String(length=50),
            server_default="customer_visible",
            nullable=False,
        ),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["message_id"], ["messages.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["source_message_attachment_id"], ["message_attachments.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["ticket_id"], ["tickets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["uploaded_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    for column in (
        "message_id",
        "source_message_attachment_id",
        "storage_key",
        "ticket_id",
        "uploaded_by_user_id",
        "visibility",
    ):
        op.create_index(op.f(f"ix_ticket_attachments_{column}"), "ticket_attachments", [column], unique=False)


def downgrade() -> None:
    for column in (
        "visibility",
        "uploaded_by_user_id",
        "ticket_id",
        "storage_key",
        "source_message_attachment_id",
        "message_id",
    ):
        op.drop_index(op.f(f"ix_ticket_attachments_{column}"), table_name="ticket_attachments")
    op.drop_table("ticket_attachments")

    for column in (
        "created_by_source",
        "feedback_state",
        "first_response_at",
        "assigned_at",
        "sla_due_at",
        "required_support_role",
        "subcategory",
        "order_id",
    ):
        op.drop_index(op.f(f"ix_tickets_{column}"), table_name="tickets")
    op.drop_constraint("fk_tickets_order_id_orders", "tickets", type_="foreignkey")
    for column in (
        "created_by_source",
        "feedback_state",
        "first_response_at",
        "assigned_at",
        "sla_due_at",
        "assignment_method",
        "required_support_role",
        "subcategory",
        "internal_ai_summary",
        "customer_facing_summary",
        "description",
        "order_id",
    ):
        op.drop_column("tickets", column)
