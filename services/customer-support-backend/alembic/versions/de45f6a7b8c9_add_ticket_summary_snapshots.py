"""add ticket summary snapshots

Revision ID: de45f6a7b8c9
Revises: cd34e5f6a7b8
Create Date: 2026-08-11 00:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision: str = "de45f6a7b8c9"
down_revision: Union[str, None] = "cd34e5f6a7b8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "ticket_summary_snapshots",
        sa.Column("ticket_id", sa.UUID(), nullable=False),
        sa.Column("summary_type", sa.String(length=50), nullable=False),
        sa.Column("summary_version", sa.Integer(), nullable=False),
        sa.Column("summary_text", sa.Text(), nullable=False),
        sa.Column("source_version", sa.String(length=128), nullable=False),
        sa.Column("provider", sa.String(length=50), nullable=False),
        sa.Column("model_name", sa.String(length=100), nullable=False),
        sa.Column("prompt_version", sa.String(length=50), nullable=False),
        sa.Column("used_fallback", sa.Boolean(), nullable=False),
        sa.Column("validation_result", sa.String(length=50), server_default="passed", nullable=False),
        sa.Column("validation_violations", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("is_current", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("stale_reason", sa.Text(), nullable=True),
        sa.Column("context_json", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("generated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("invalidated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(["ticket_id"], ["tickets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ticket_summary_snapshots_generated_at", "ticket_summary_snapshots", ["generated_at"])
    op.create_index("ix_ticket_summary_snapshots_is_current", "ticket_summary_snapshots", ["is_current"])
    op.create_index("ix_ticket_summary_snapshots_source_version", "ticket_summary_snapshots", ["source_version"])
    op.create_index("ix_ticket_summary_snapshots_summary_type", "ticket_summary_snapshots", ["summary_type"])
    op.create_index("ix_ticket_summary_snapshots_ticket_id", "ticket_summary_snapshots", ["ticket_id"])
    op.create_index(
        "uq_ticket_summary_snapshots_current_type",
        "ticket_summary_snapshots",
        ["ticket_id", "summary_type"],
        unique=True,
        postgresql_where=sa.text("is_current = true"),
    )


def downgrade() -> None:
    op.drop_index("uq_ticket_summary_snapshots_current_type", table_name="ticket_summary_snapshots")
    op.drop_index("ix_ticket_summary_snapshots_ticket_id", table_name="ticket_summary_snapshots")
    op.drop_index("ix_ticket_summary_snapshots_summary_type", table_name="ticket_summary_snapshots")
    op.drop_index("ix_ticket_summary_snapshots_source_version", table_name="ticket_summary_snapshots")
    op.drop_index("ix_ticket_summary_snapshots_is_current", table_name="ticket_summary_snapshots")
    op.drop_index("ix_ticket_summary_snapshots_generated_at", table_name="ticket_summary_snapshots")
    op.drop_table("ticket_summary_snapshots")
