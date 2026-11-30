"""add phase 1 commercial foundation

Revision ID: c6d7e8f9a0b1
Revises: b5c6d7e8f9a0
Create Date: 2026-08-24
"""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
import uuid

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "c6d7e8f9a0b1"
down_revision: str | None = "b5c6d7e8f9a0"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


COMPANY_DOMAIN_STATUS_ENUM = "company_domain_verification_status"
SUBSCRIPTION_PLAN_ENUM = "subscription_plan"
SUBSCRIPTION_STATUS_ENUM = "subscription_status"
QUEUE_AI_HANDLING_MODE_ENUM = "queue_ai_handling_mode"


def upgrade() -> None:
    company_domain_status = postgresql.ENUM(
        "unverified",
        "verified",
        "failed",
        name=COMPANY_DOMAIN_STATUS_ENUM,
    )
    company_domain_status.create(op.get_bind(), checkfirst=True)

    subscription_plan = postgresql.ENUM(
        "starter",
        "business",
        "enterprise",
        name=SUBSCRIPTION_PLAN_ENUM,
    )
    subscription_plan.create(op.get_bind(), checkfirst=True)

    subscription_status = postgresql.ENUM(
        "trialing",
        "active",
        "past_due",
        "canceled",
        "suspended",
        name=SUBSCRIPTION_STATUS_ENUM,
    )
    subscription_status.create(op.get_bind(), checkfirst=True)

    queue_ai_handling_mode = postgresql.ENUM(
        "ai_allowed",
        "human_only",
        name=QUEUE_AI_HANDLING_MODE_ENUM,
    )
    queue_ai_handling_mode.create(op.get_bind(), checkfirst=True)

    op.add_column(
        "tenants",
        sa.Column(
            "ai_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
    )
    op.create_index("ix_tenants_ai_enabled", "tenants", ["ai_enabled"])

    op.add_column(
        "company_profiles",
        sa.Column("company_domain", sa.String(length=255), nullable=True),
    )
    op.add_column(
        "company_profiles",
        sa.Column(
            "domain_verification_status",
            postgresql.ENUM(
                "unverified",
                "verified",
                "failed",
                name=COMPANY_DOMAIN_STATUS_ENUM,
                create_type=False,
            ),
            nullable=False,
            server_default=sa.text("'unverified'"),
        ),
    )
    op.add_column(
        "company_profiles",
        sa.Column("domain_verified_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_company_profiles_company_domain",
        "company_profiles",
        ["company_domain"],
    )
    op.create_index(
        "ix_company_profiles_domain_verification_status",
        "company_profiles",
        ["domain_verification_status"],
    )

    op.add_column(
        "support_queues",
        sa.Column(
            "ai_handling_mode",
            postgresql.ENUM(
                "ai_allowed",
                "human_only",
                name=QUEUE_AI_HANDLING_MODE_ENUM,
                create_type=False,
            ),
            nullable=False,
            server_default=sa.text("'ai_allowed'"),
        ),
    )
    op.create_index(
        "ix_support_queues_ai_handling_mode",
        "support_queues",
        ["ai_handling_mode"],
    )

    op.create_table(
        "subscriptions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "plan",
            postgresql.ENUM(
                "starter",
                "business",
                "enterprise",
                name=SUBSCRIPTION_PLAN_ENUM,
                create_type=False,
            ),
            nullable=False,
            server_default=sa.text("'business'"),
        ),
        sa.Column(
            "status",
            postgresql.ENUM(
                "trialing",
                "active",
                "past_due",
                "canceled",
                "suspended",
                name=SUBSCRIPTION_STATUS_ENUM,
                create_type=False,
            ),
            nullable=False,
            server_default=sa.text("'trialing'"),
        ),
        sa.Column("trial_started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("trial_ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("current_period_start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("current_period_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "cancel_at_period_end",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("billing_provider", sa.String(length=50), nullable=True),
        sa.Column("billing_customer_id", sa.String(length=255), nullable=True),
        sa.Column("billing_subscription_id", sa.String(length=255), nullable=True),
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
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", name="uq_subscriptions_tenant_id"),
    )

    subscriptions_table = sa.table(
        "subscriptions",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("tenant_id", postgresql.UUID(as_uuid=True)),
        sa.column(
            "plan",
            postgresql.ENUM(
                "starter",
                "business",
                "enterprise",
                name=SUBSCRIPTION_PLAN_ENUM,
                create_type=False,
            ),
        ),
        sa.column(
            "status",
            postgresql.ENUM(
                "trialing",
                "active",
                "past_due",
                "canceled",
                "suspended",
                name=SUBSCRIPTION_STATUS_ENUM,
                create_type=False,
            ),
        ),
        sa.column("trial_started_at", sa.DateTime(timezone=True)),
        sa.column("trial_ends_at", sa.DateTime(timezone=True)),
        sa.column("current_period_start", sa.DateTime(timezone=True)),
        sa.column("current_period_end", sa.DateTime(timezone=True)),
        sa.column("cancel_at_period_end", sa.Boolean()),
    )
    tenant_ids = [
        row[0]
        for row in op.get_bind().execute(sa.text("SELECT id FROM tenants")).all()
    ]
    now = datetime.now(UTC)
    trial_ends_at = now + timedelta(days=14)
    if tenant_ids:
        op.bulk_insert(
            subscriptions_table,
            [
                {
                    "id": uuid.uuid4(),
                    "tenant_id": tenant_id,
                    "plan": "business",
                    "status": "trialing",
                    "trial_started_at": now,
                    "trial_ends_at": trial_ends_at,
                    "current_period_start": now,
                    "current_period_end": trial_ends_at,
                    "cancel_at_period_end": False,
                }
                for tenant_id in tenant_ids
            ],
        )

    op.create_index("ix_subscriptions_tenant_id", "subscriptions", ["tenant_id"], unique=True)
    op.create_index("ix_subscriptions_plan", "subscriptions", ["plan"])
    op.create_index("ix_subscriptions_status", "subscriptions", ["status"])


def downgrade() -> None:
    op.drop_index("ix_subscriptions_status", table_name="subscriptions")
    op.drop_index("ix_subscriptions_plan", table_name="subscriptions")
    op.drop_index("ix_subscriptions_tenant_id", table_name="subscriptions")
    op.drop_table("subscriptions")

    op.drop_index(
        "ix_support_queues_ai_handling_mode",
        table_name="support_queues",
    )
    op.drop_column("support_queues", "ai_handling_mode")

    op.drop_index(
        "ix_company_profiles_domain_verification_status",
        table_name="company_profiles",
    )
    op.drop_index(
        "ix_company_profiles_company_domain",
        table_name="company_profiles",
    )
    op.drop_column("company_profiles", "domain_verified_at")
    op.drop_column("company_profiles", "domain_verification_status")
    op.drop_column("company_profiles", "company_domain")

    op.drop_index("ix_tenants_ai_enabled", table_name="tenants")
    op.drop_column("tenants", "ai_enabled")

    postgresql.ENUM(
        "ai_allowed",
        "human_only",
        name=QUEUE_AI_HANDLING_MODE_ENUM,
    ).drop(op.get_bind(), checkfirst=True)
    postgresql.ENUM(
        "trialing",
        "active",
        "past_due",
        "canceled",
        "suspended",
        name=SUBSCRIPTION_STATUS_ENUM,
    ).drop(op.get_bind(), checkfirst=True)
    postgresql.ENUM(
        "starter",
        "business",
        "enterprise",
        name=SUBSCRIPTION_PLAN_ENUM,
    ).drop(op.get_bind(), checkfirst=True)
    postgresql.ENUM(
        "unverified",
        "verified",
        "failed",
        name=COMPANY_DOMAIN_STATUS_ENUM,
    ).drop(op.get_bind(), checkfirst=True)
