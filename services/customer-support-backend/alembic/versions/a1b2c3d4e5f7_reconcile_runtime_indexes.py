"""Reconcile runtime query indexes with model metadata.

Revision ID: a1b2c3d4e5f7
Revises: a0b1c2d3e4f6
"""

from collections.abc import Sequence

from alembic import op

revision: str = "a1b2c3d4e5f7"
down_revision: str | None = "a0b1c2d3e4f6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        "ix_support_agent_profiles_user_id",
        "support_agent_profiles",
        ["user_id"],
    )
    op.create_index(
        "ix_ticket_queue_entries_required_support_role",
        "ticket_queue_entries",
        ["required_support_role"],
    )
    op.create_index(
        "ix_ticket_queue_entries_priority_rank",
        "ticket_queue_entries",
        ["priority_rank"],
    )
    op.create_index(
        "ix_ticket_queue_entries_entered_at",
        "ticket_queue_entries",
        ["entered_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_ticket_queue_entries_entered_at",
        table_name="ticket_queue_entries",
    )
    op.drop_index(
        "ix_ticket_queue_entries_priority_rank",
        table_name="ticket_queue_entries",
    )
    op.drop_index(
        "ix_ticket_queue_entries_required_support_role",
        table_name="ticket_queue_entries",
    )
    op.drop_index(
        "ix_support_agent_profiles_user_id",
        table_name="support_agent_profiles",
    )
