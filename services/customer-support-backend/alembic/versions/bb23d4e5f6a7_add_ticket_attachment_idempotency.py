"""add ticket attachment idempotency

Revision ID: bb23d4e5f6a7
Revises: aa12c3d4e5f6
Create Date: 2026-08-10 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op


revision: str = "bb23d4e5f6a7"
down_revision: Union[str, Sequence[str], None] = "aa12c3d4e5f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_ticket_attachments_ticket_source_message_attachment",
        "ticket_attachments",
        ["ticket_id", "source_message_attachment_id"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_ticket_attachments_ticket_source_message_attachment",
        "ticket_attachments",
        type_="unique",
    )
