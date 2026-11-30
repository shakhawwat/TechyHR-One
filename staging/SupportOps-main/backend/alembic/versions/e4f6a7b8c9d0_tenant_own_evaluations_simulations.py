"""tenant own evaluations simulations

Revision ID: e4f6a7b8c9d0
Revises: d3e4f6a7b8c9
Create Date: 2026-08-13 00:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision: str = "e4f6a7b8c9d0"
down_revision: Union[str, Sequence[str], None] = "d3e4f6a7b8c9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


LEGACY_TENANT_SQL = "'00000000-0000-0000-0000-000000000001'::uuid"


def upgrade() -> None:
    op.add_column(
        "evaluation_datasets",
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text(LEGACY_TENANT_SQL),
            nullable=False,
        ),
    )
    op.create_foreign_key(
        "fk_evaluation_datasets_tenant_id_tenants",
        "evaluation_datasets",
        "tenants",
        ["tenant_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index(
        "ix_evaluation_datasets_tenant_id",
        "evaluation_datasets",
        ["tenant_id"],
    )

    op.add_column(
        "evaluation_executions",
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text(LEGACY_TENANT_SQL),
            nullable=False,
        ),
    )
    op.execute(
        """
        UPDATE evaluation_executions AS execution
        SET tenant_id = dataset.tenant_id
        FROM evaluation_datasets AS dataset
        WHERE execution.dataset_id = dataset.id
        """
    )
    op.create_foreign_key(
        "fk_evaluation_executions_tenant_id_tenants",
        "evaluation_executions",
        "tenants",
        ["tenant_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index(
        "ix_evaluation_executions_tenant_id",
        "evaluation_executions",
        ["tenant_id"],
    )

    op.add_column(
        "simulation_runs",
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text(LEGACY_TENANT_SQL),
            nullable=False,
        ),
    )
    op.create_foreign_key(
        "fk_simulation_runs_tenant_id_tenants",
        "simulation_runs",
        "tenants",
        ["tenant_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index(
        "ix_simulation_runs_tenant_id",
        "simulation_runs",
        ["tenant_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_simulation_runs_tenant_id", table_name="simulation_runs")
    op.drop_constraint(
        "fk_simulation_runs_tenant_id_tenants",
        "simulation_runs",
        type_="foreignkey",
    )
    op.drop_column("simulation_runs", "tenant_id")

    op.drop_index(
        "ix_evaluation_executions_tenant_id",
        table_name="evaluation_executions",
    )
    op.drop_constraint(
        "fk_evaluation_executions_tenant_id_tenants",
        "evaluation_executions",
        type_="foreignkey",
    )
    op.drop_column("evaluation_executions", "tenant_id")

    op.drop_index(
        "ix_evaluation_datasets_tenant_id",
        table_name="evaluation_datasets",
    )
    op.drop_constraint(
        "fk_evaluation_datasets_tenant_id_tenants",
        "evaluation_datasets",
        type_="foreignkey",
    )
    op.drop_column("evaluation_datasets", "tenant_id")
