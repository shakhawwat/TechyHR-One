"""add tenant foundation

Revision ID: b1c2d3e4f6a7
Revises: de45f6a7b8c9
Create Date: 2026-08-12 00:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "b1c2d3e4f6a7"
down_revision: Union[str, Sequence[str], None] = "de45f6a7b8c9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


LEGACY_TENANT_ID = "00000000-0000-0000-0000-000000000001"
LEGACY_TENANT_NAME = "SupportOps Legacy Workspace"
LEGACY_TENANT_SLUG = "supportops-legacy"

tenant_status = postgresql.ENUM(
    "active",
    "inactive",
    name="tenant_status",
    create_type=False,
)
tenant_membership_role = postgresql.ENUM(
    "customer",
    "support_agent",
    "supervisor",
    "administrator",
    name="tenant_membership_role",
    create_type=False,
)


def _legacy_tenant_column() -> sa.Column:
    return sa.Column(
        "tenant_id",
        postgresql.UUID(as_uuid=True),
        sa.ForeignKey("tenants.id", ondelete="RESTRICT"),
        server_default=sa.text(f"'{LEGACY_TENANT_ID}'::uuid"),
        nullable=False,
    )


def upgrade() -> None:
    bind = op.get_bind()
    tenant_status.create(bind, checkfirst=True)
    tenant_membership_role.create(bind, checkfirst=True)

    op.create_table(
        "tenants",
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("slug", sa.String(length=100), nullable=False),
        sa.Column(
            "status",
            tenant_status,
            server_default="active",
            nullable=False,
        ),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_tenants_slug"), "tenants", ["slug"], unique=True)
    op.create_index(op.f("ix_tenants_status"), "tenants", ["status"])

    op.execute(
        sa.text(
            """
            INSERT INTO tenants (id, name, slug, status)
            VALUES (CAST(:tenant_id AS uuid), :name, :slug, 'active')
            ON CONFLICT (id) DO NOTHING
            """
        ).bindparams(
            tenant_id=LEGACY_TENANT_ID,
            name=LEGACY_TENANT_NAME,
            slug=LEGACY_TENANT_SLUG,
        )
    )

    op.create_table(
        "tenant_memberships",
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("role", tenant_membership_role, nullable=False),
        sa.Column(
            "is_active",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "tenant_id",
            "user_id",
            name="uq_tenant_memberships_tenant_user",
        ),
    )
    op.create_index(
        op.f("ix_tenant_memberships_is_active"),
        "tenant_memberships",
        ["is_active"],
    )
    op.create_index(
        op.f("ix_tenant_memberships_role"),
        "tenant_memberships",
        ["role"],
    )
    op.create_index(
        op.f("ix_tenant_memberships_tenant_id"),
        "tenant_memberships",
        ["tenant_id"],
    )
    op.create_index(
        op.f("ix_tenant_memberships_user_id"),
        "tenant_memberships",
        ["user_id"],
    )

    op.execute(
        sa.text(
            f"""
            INSERT INTO tenant_memberships (
                id,
                tenant_id,
                user_id,
                role,
                is_active
            )
            SELECT
                (
                    substr(md5(users.id::text || '|legacy-membership'), 1, 8)
                    || '-'
                    || substr(md5(users.id::text || '|legacy-membership'), 9, 4)
                    || '-'
                    || substr(md5(users.id::text || '|legacy-membership'), 13, 4)
                    || '-'
                    || substr(md5(users.id::text || '|legacy-membership'), 17, 4)
                    || '-'
                    || substr(md5(users.id::text || '|legacy-membership'), 21, 12)
                )::uuid,
                '{LEGACY_TENANT_ID}'::uuid,
                users.id,
                users.role::text::tenant_membership_role,
                users.is_active
            FROM users
            ON CONFLICT (tenant_id, user_id) DO NOTHING
            """
        )
    )

    for table_name in (
        "customers",
        "orders",
        "tickets",
        "support_queues",
        "support_agent_profiles",
        "knowledge_documents",
    ):
        op.add_column(table_name, _legacy_tenant_column())
        op.create_index(
            op.f(f"ix_{table_name}_tenant_id"),
            table_name,
            ["tenant_id"],
        )


def downgrade() -> None:
    for table_name in (
        "knowledge_documents",
        "support_agent_profiles",
        "support_queues",
        "tickets",
        "orders",
        "customers",
    ):
        op.drop_index(op.f(f"ix_{table_name}_tenant_id"), table_name=table_name)
        op.drop_column(table_name, "tenant_id")

    op.drop_index(op.f("ix_tenant_memberships_user_id"), table_name="tenant_memberships")
    op.drop_index(
        op.f("ix_tenant_memberships_tenant_id"),
        table_name="tenant_memberships",
    )
    op.drop_index(op.f("ix_tenant_memberships_role"), table_name="tenant_memberships")
    op.drop_index(
        op.f("ix_tenant_memberships_is_active"),
        table_name="tenant_memberships",
    )
    op.drop_table("tenant_memberships")

    op.drop_index(op.f("ix_tenants_status"), table_name="tenants")
    op.drop_index(op.f("ix_tenants_slug"), table_name="tenants")
    op.drop_table("tenants")

    tenant_membership_role.drop(op.get_bind(), checkfirst=True)
    tenant_status.drop(op.get_bind(), checkfirst=True)
