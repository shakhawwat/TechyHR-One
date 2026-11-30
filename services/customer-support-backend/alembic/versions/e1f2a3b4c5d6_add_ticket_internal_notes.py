"""add_ticket_internal_notes

Revision ID: e1f2a3b4c5d6
Revises: 2a3b4c5d6e7f
Create Date: 2026-07-18 00:01:00.000000

"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "e1f2a3b4c5d6"
down_revision = "2a3b4c5d6e7f"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ticket_internal_notes",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            nullable=False,
        ),
        sa.Column(
            "ticket_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tickets.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "author_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column(
            "is_edited",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "edited_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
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
    )
    op.create_index(
        "ix_ticket_internal_notes_ticket_id",
        "ticket_internal_notes",
        ["ticket_id"],
    )
    op.create_index(
        "ix_ticket_internal_notes_author_user_id",
        "ticket_internal_notes",
        ["author_user_id"],
    )
    op.create_index(
        "ix_ticket_internal_notes_ticket_created",
        "ticket_internal_notes",
        ["ticket_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_ticket_internal_notes_ticket_created",
        table_name="ticket_internal_notes",
    )
    op.drop_index(
        "ix_ticket_internal_notes_author_user_id",
        table_name="ticket_internal_notes",
    )
    op.drop_index(
        "ix_ticket_internal_notes_ticket_id",
        table_name="ticket_internal_notes",
    )
    op.drop_table("ticket_internal_notes")
