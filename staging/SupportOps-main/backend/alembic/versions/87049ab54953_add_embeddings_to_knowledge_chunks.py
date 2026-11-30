"""add embeddings to knowledge chunks

Revision ID: 87049ab54953
Revises: cf81472fd0ed
Create Date: 2026-07-14 18:03:42.127259
"""

from collections.abc import Sequence

import pgvector.sqlalchemy
import sqlalchemy as sa
from alembic import op


revision: str = "87049ab54953"
down_revision: str | Sequence[str] | None = "cf81472fd0ed"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.add_column(
        "knowledge_chunks",
        sa.Column(
            "embedding",
            pgvector.sqlalchemy.vector.VECTOR(dim=384),
            nullable=True,
        ),
    )
    op.add_column(
        "knowledge_chunks",
        sa.Column(
            "embedding_model",
            sa.String(length=255),
            nullable=True,
        ),
    )
    op.add_column(
        "knowledge_chunks",
        sa.Column(
            "embedded_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column(
        "knowledge_chunks",
        "embedded_at",
    )
    op.drop_column(
        "knowledge_chunks",
        "embedding_model",
    )
    op.drop_column(
        "knowledge_chunks",
        "embedding",
    )
