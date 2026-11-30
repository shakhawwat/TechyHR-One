"""tenant local assignment uniqueness

Revision ID: c2d3e4f6a7b8
Revises: b1c2d3e4f6a7
Create Date: 2026-08-12 00:00:00.000000

"""

from typing import Sequence, Union

from alembic import op


revision: str = "c2d3e4f6a7b8"
down_revision: Union[str, Sequence[str], None] = "b1c2d3e4f6a7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE support_queues "
        "DROP CONSTRAINT IF EXISTS support_queues_name_key"
    )
    op.execute("DROP INDEX IF EXISTS ix_support_queues_name")
    op.create_unique_constraint(
        "uq_support_queues_tenant_name",
        "support_queues",
        ["tenant_id", "name"],
    )

    op.execute(
        "ALTER TABLE support_agent_profiles "
        "DROP CONSTRAINT IF EXISTS support_agent_profiles_user_id_key"
    )
    op.execute("DROP INDEX IF EXISTS ix_support_agent_profiles_user_id")
    op.create_unique_constraint(
        "uq_support_agent_profiles_tenant_user",
        "support_agent_profiles",
        ["tenant_id", "user_id"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_support_agent_profiles_tenant_user",
        "support_agent_profiles",
        type_="unique",
    )
    op.create_index(
        "ix_support_agent_profiles_user_id",
        "support_agent_profiles",
        ["user_id"],
        unique=True,
    )

    op.drop_constraint(
        "uq_support_queues_tenant_name",
        "support_queues",
        type_="unique",
    )
    op.create_index(
        "ix_support_queues_name",
        "support_queues",
        ["name"],
        unique=True,
    )
