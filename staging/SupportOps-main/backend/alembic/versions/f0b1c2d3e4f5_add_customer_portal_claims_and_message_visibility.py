"""add customer portal claims and message visibility

Revision ID: f0b1c2d3e4f5
Revises: c446d78fe844
Create Date: 2026-07-18 23:30:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "f0b1c2d3e4f5"
down_revision: Union[str, Sequence[str], None] = "c446d78fe844"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


message_visibility = sa.Enum(
    "customer_visible",
    "staff_only",
    name="message_visibility",
)


def upgrade() -> None:
    message_visibility.create(op.get_bind(), checkfirst=True)
    op.add_column(
        "messages",
        sa.Column(
            "visibility",
            message_visibility,
            server_default="staff_only",
            nullable=False,
        ),
    )
    op.create_index(
        op.f("ix_messages_visibility"),
        "messages",
        ["visibility"],
        unique=False,
    )

    op.execute(
        """
        UPDATE messages
        SET visibility = CASE
            WHEN sender_type = 'customer' THEN 'customer_visible'
            WHEN sender_type = 'support_agent'
                 AND message_metadata ? 'source_draft_id'
            THEN 'customer_visible'
            ELSE 'staff_only'
        END::message_visibility
        """
    )

    op.create_table(
        "customer_portal_claims",
        sa.Column("token_hash", sa.String(length=128), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("ticket_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "conversation_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["customer_id"], ["customers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["ticket_id"], ["tickets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_customer_portal_claims_customer_id"),
        "customer_portal_claims",
        ["customer_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_customer_portal_claims_expires_at"),
        "customer_portal_claims",
        ["expires_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_customer_portal_claims_ticket_id"),
        "customer_portal_claims",
        ["ticket_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_customer_portal_claims_token_hash"),
        "customer_portal_claims",
        ["token_hash"],
        unique=True,
    )
    op.create_index(
        op.f("ix_customer_portal_claims_user_id"),
        "customer_portal_claims",
        ["user_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_customer_portal_claims_user_id"), table_name="customer_portal_claims")
    op.drop_index(op.f("ix_customer_portal_claims_token_hash"), table_name="customer_portal_claims")
    op.drop_index(op.f("ix_customer_portal_claims_ticket_id"), table_name="customer_portal_claims")
    op.drop_index(op.f("ix_customer_portal_claims_expires_at"), table_name="customer_portal_claims")
    op.drop_index(op.f("ix_customer_portal_claims_customer_id"), table_name="customer_portal_claims")
    op.drop_table("customer_portal_claims")
    op.drop_index(op.f("ix_messages_visibility"), table_name="messages")
    op.drop_column("messages", "visibility")
    message_visibility.drop(op.get_bind(), checkfirst=True)
