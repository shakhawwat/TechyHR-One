"""bind_response_drafts_to_approvals

Revision ID: 9f1a2b3c4d5e
Revises: 524a5942e5f9
Create Date: 2026-08-02 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "9f1a2b3c4d5e"
down_revision: Union[str, Sequence[str], None] = "524a5942e5f9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "ticket_response_drafts",
        sa.Column("approval_request_id", sa.UUID(), nullable=True),
    )
    op.create_index(
        op.f("ix_ticket_response_drafts_approval_request_id"),
        "ticket_response_drafts",
        ["approval_request_id"],
        unique=False,
    )
    op.create_foreign_key(
        "fk_ticket_response_drafts_approval_request_id_approval_requests",
        "ticket_response_drafts",
        "approval_requests",
        ["approval_request_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(
        "fk_ticket_response_drafts_approval_request_id_approval_requests",
        "ticket_response_drafts",
        type_="foreignkey",
    )
    op.drop_index(
        op.f("ix_ticket_response_drafts_approval_request_id"),
        table_name="ticket_response_drafts",
    )
    op.drop_column("ticket_response_drafts", "approval_request_id")
