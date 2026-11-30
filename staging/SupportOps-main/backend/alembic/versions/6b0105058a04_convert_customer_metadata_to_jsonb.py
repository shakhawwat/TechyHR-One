"""convert customer metadata to jsonb

Revision ID: 6b0105058a04
Revises: 6097faa714ed
Create Date: 2026-07-13

"""

from collections.abc import Sequence

from alembic import op


revision: str = "6b0105058a04"
down_revision: str | Sequence[str] | None = "6097faa714ed"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE customers
        ALTER COLUMN metadata_json DROP DEFAULT
        """
    )

    op.execute(
        """
        ALTER TABLE customers
        ALTER COLUMN metadata_json TYPE jsonb
        USING metadata_json::jsonb
        """
    )

    op.execute(
        """
        ALTER TABLE customers
        ALTER COLUMN metadata_json
        SET DEFAULT '{}'::jsonb
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE customers
        ALTER COLUMN metadata_json DROP DEFAULT
        """
    )

    op.execute(
        """
        ALTER TABLE customers
        ALTER COLUMN metadata_json TYPE json
        USING metadata_json::json
        """
    )

    op.execute(
        """
        ALTER TABLE customers
        ALTER COLUMN metadata_json
        SET DEFAULT '{}'::json
        """
    )
