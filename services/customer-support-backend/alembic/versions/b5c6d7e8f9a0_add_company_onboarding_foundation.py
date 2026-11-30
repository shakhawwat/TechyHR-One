"""add company onboarding foundation

Revision ID: b5c6d7e8f9a0
Revises: a4b5c6d7e8f9
Create Date: 2026-08-24
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "b5c6d7e8f9a0"
down_revision: str | None = "a4b5c6d7e8f9"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


ONBOARDING_STATUS_ENUM_NAME = "workspace_onboarding_status"


def upgrade() -> None:
    # ------------------------------------------------------------------
    # PostgreSQL enum
    #
    # We create it explicitly once.
    # create_type=False prevents op.create_table() from trying to create
    # the same PostgreSQL type a second time.
    # ------------------------------------------------------------------

    onboarding_status_create = postgresql.ENUM(
        "in_progress",
        "ready",
        "completed",
        name=ONBOARDING_STATUS_ENUM_NAME,
    )

    onboarding_status_create.create(
        op.get_bind(),
        checkfirst=True,
    )

    onboarding_status_column = postgresql.ENUM(
        "in_progress",
        "ready",
        "completed",
        name=ONBOARDING_STATUS_ENUM_NAME,
        create_type=False,
    )

    # ------------------------------------------------------------------
    # Company profiles
    # ------------------------------------------------------------------

    op.create_table(
        "company_profiles",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column(
            "website",
            sa.String(length=500),
            nullable=True,
        ),
        sa.Column(
            "industry",
            sa.String(length=100),
            nullable=True,
        ),
        sa.Column(
            "company_size",
            sa.String(length=50),
            nullable=True,
        ),
        sa.Column(
            "country",
            sa.String(length=100),
            nullable=True,
        ),
        sa.Column(
            "timezone",
            sa.String(length=100),
            nullable=False,
            server_default=sa.text("'UTC'"),
        ),
        sa.Column(
            "primary_language",
            sa.String(length=50),
            nullable=False,
            server_default=sa.text("'English'"),
        ),
        sa.Column(
            "monthly_support_volume",
            sa.Integer(),
            nullable=True,
        ),
        sa.Column(
            "logo_url",
            sa.String(length=1000),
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
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "id",
        ),
        sa.UniqueConstraint(
            "tenant_id",
            name="uq_company_profiles_tenant_id",
        ),
    )

    op.create_index(
        "ix_company_profiles_tenant_id",
        "company_profiles",
        ["tenant_id"],
        unique=True,
    )

    # ------------------------------------------------------------------
    # Persistent workspace onboarding state
    # ------------------------------------------------------------------

    op.create_table(
        "workspace_onboarding",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column(
            "status",
            onboarding_status_column,
            nullable=False,
            server_default=sa.text("'in_progress'"),
        ),
        sa.Column(
            "current_step",
            sa.String(length=50),
            nullable=False,
            server_default=sa.text("'company'"),
        ),
        sa.Column(
            "team_step_skipped",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "completed_at",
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
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "id",
        ),
        sa.UniqueConstraint(
            "tenant_id",
            name="uq_workspace_onboarding_tenant_id",
        ),
    )

    op.create_index(
        "ix_workspace_onboarding_tenant_id",
        "workspace_onboarding",
        ["tenant_id"],
        unique=True,
    )

    op.create_index(
        "ix_workspace_onboarding_status",
        "workspace_onboarding",
        ["status"],
        unique=False,
    )


def downgrade() -> None:
    # ------------------------------------------------------------------
    # Workspace onboarding
    # ------------------------------------------------------------------

    op.drop_index(
        "ix_workspace_onboarding_status",
        table_name="workspace_onboarding",
    )

    op.drop_index(
        "ix_workspace_onboarding_tenant_id",
        table_name="workspace_onboarding",
    )

    op.drop_table(
        "workspace_onboarding",
    )

    # ------------------------------------------------------------------
    # Company profiles
    # ------------------------------------------------------------------

    op.drop_index(
        "ix_company_profiles_tenant_id",
        table_name="company_profiles",
    )

    op.drop_table(
        "company_profiles",
    )

    # ------------------------------------------------------------------
    # PostgreSQL enum
    # ------------------------------------------------------------------

    onboarding_status = postgresql.ENUM(
        "in_progress",
        "ready",
        "completed",
        name=ONBOARDING_STATUS_ENUM_NAME,
    )

    onboarding_status.drop(
        op.get_bind(),
        checkfirst=True,
    )