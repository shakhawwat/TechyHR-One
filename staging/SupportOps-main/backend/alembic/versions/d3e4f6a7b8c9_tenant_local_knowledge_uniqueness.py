"""tenant local knowledge uniqueness

Revision ID: d3e4f6a7b8c9
Revises: c2d3e4f6a7b8
Create Date: 2026-08-13 00:00:00.000000

"""

from typing import Sequence, Union

from alembic import op


revision: str = "d3e4f6a7b8c9"
down_revision: Union[str, Sequence[str], None] = "c2d3e4f6a7b8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint(
        "uq_knowledge_documents_slug_version",
        "knowledge_documents",
        type_="unique",
    )
    op.create_unique_constraint(
        "uq_knowledge_documents_tenant_slug_version",
        "knowledge_documents",
        ["tenant_id", "slug", "version"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_knowledge_documents_tenant_slug_version",
        "knowledge_documents",
        type_="unique",
    )
    op.create_unique_constraint(
        "uq_knowledge_documents_slug_version",
        "knowledge_documents",
        ["slug", "version"],
    )
