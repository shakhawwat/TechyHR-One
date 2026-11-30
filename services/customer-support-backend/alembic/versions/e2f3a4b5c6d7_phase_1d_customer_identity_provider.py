"""phase 1d customer identity provider

Revision ID: e2f3a4b5c6d7
Revises: d0e1f2a3b4c5
Create Date: 2026-08-22 14:30:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e2f3a4b5c6d7"
down_revision: Union[str, Sequence[str], None] = "d0e1f2a3b4c5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


user_identity_kind = sa.Enum(
    "customer",
    "staff",
    "platform",
    name="user_identity_kind",
)
user_auth_provider = sa.Enum(
    "legacy_password",
    "firebase",
    "customer_portal",
    name="user_auth_provider",
)


def upgrade() -> None:
    user_identity_kind.create(op.get_bind(), checkfirst=True)
    user_auth_provider.create(op.get_bind(), checkfirst=True)

    op.add_column(
        "users",
        sa.Column(
            "identity_kind",
            user_identity_kind,
            server_default="customer",
            nullable=False,
        ),
    )
    op.add_column(
        "users",
        sa.Column(
            "auth_provider",
            user_auth_provider,
            server_default="legacy_password",
            nullable=False,
        ),
    )
    op.add_column(
        "users",
        sa.Column(
            "password_login_enabled",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
    )
    op.alter_column("users", "hashed_password", nullable=True)

    op.execute(
        """
        UPDATE users
        SET identity_kind = CASE
            WHEN role = 'administrator' AND EXISTS (
                SELECT 1 FROM platform_access
                WHERE platform_access.user_id = users.id
                  AND platform_access.is_active IS TRUE
            ) THEN 'platform'::user_identity_kind
            WHEN role = 'customer' THEN 'customer'::user_identity_kind
            ELSE 'staff'::user_identity_kind
        END,
        auth_provider = CASE
            WHEN role = 'customer'
                 AND EXISTS (
                    SELECT 1 FROM customers
                    WHERE customers.user_id = users.id
                 )
                 AND firebase_uid IS NULL
            THEN 'customer_portal'::user_auth_provider
            WHEN firebase_uid IS NOT NULL THEN 'firebase'::user_auth_provider
            ELSE 'legacy_password'::user_auth_provider
        END,
        password_login_enabled = CASE
            WHEN role = 'customer'
                 AND EXISTS (
                    SELECT 1 FROM customers
                    WHERE customers.user_id = users.id
                 )
                 AND firebase_uid IS NULL
            THEN false
            ELSE true
        END
        """
    )

    op.create_index(
        op.f("ix_users_identity_kind"),
        "users",
        ["identity_kind"],
        unique=False,
    )
    op.create_index(
        op.f("ix_users_auth_provider"),
        "users",
        ["auth_provider"],
        unique=False,
    )
    op.create_index(
        op.f("ix_users_password_login_enabled"),
        "users",
        ["password_login_enabled"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_users_password_login_enabled"), table_name="users")
    op.drop_index(op.f("ix_users_auth_provider"), table_name="users")
    op.drop_index(op.f("ix_users_identity_kind"), table_name="users")
    op.execute(
        """
        UPDATE users
        SET hashed_password = '' WHERE hashed_password IS NULL
        """
    )
    op.alter_column("users", "hashed_password", nullable=False)
    op.drop_column("users", "password_login_enabled")
    op.drop_column("users", "auth_provider")
    op.drop_column("users", "identity_kind")
    user_auth_provider.drop(op.get_bind(), checkfirst=True)
    user_identity_kind.drop(op.get_bind(), checkfirst=True)
