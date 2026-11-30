"""add staff lifecycle audit events

Revision ID: a4b5c6d7e8f9
Revises: f3a4b5c6d7e8
Create Date: 2026-08-23 23:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "a4b5c6d7e8f9"
down_revision: Union[str, Sequence[str], None] = "f3a4b5c6d7e8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "staff_lifecycle_audit_events",
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("actor_user_id", sa.UUID(), nullable=True),
        sa.Column("subject_user_id", sa.UUID(), nullable=True),
        sa.Column("membership_id", sa.UUID(), nullable=True),
        sa.Column("invitation_id", sa.UUID(), nullable=True),
        sa.Column("old_role", sa.String(length=32), nullable=True),
        sa.Column("new_role", sa.String(length=32), nullable=True),
        sa.Column(
            "metadata_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.CheckConstraint(
            "event_type IN ("
            "'employee_role_changed', "
            "'employee_deactivated', "
            "'employee_reactivated', "
            "'invitation_created', "
            "'invitation_revoked', "
            "'invitation_reissued', "
            "'invitation_accepted'"
            ")",
            name="ck_staff_lifecycle_audit_events_type",
        ),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["invitation_id"], ["staff_invitations.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["membership_id"], ["tenant_memberships.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["subject_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_staff_lifecycle_audit_events_actor_user_id"),
        "staff_lifecycle_audit_events",
        ["actor_user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_staff_lifecycle_audit_events_created_at"),
        "staff_lifecycle_audit_events",
        ["created_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_staff_lifecycle_audit_events_event_type"),
        "staff_lifecycle_audit_events",
        ["event_type"],
        unique=False,
    )
    op.create_index(
        op.f("ix_staff_lifecycle_audit_events_invitation_id"),
        "staff_lifecycle_audit_events",
        ["invitation_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_staff_lifecycle_audit_events_membership_id"),
        "staff_lifecycle_audit_events",
        ["membership_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_staff_lifecycle_audit_events_subject_user_id"),
        "staff_lifecycle_audit_events",
        ["subject_user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_staff_lifecycle_audit_events_tenant_id"),
        "staff_lifecycle_audit_events",
        ["tenant_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_staff_lifecycle_audit_events_tenant_id"),
        table_name="staff_lifecycle_audit_events",
    )
    op.drop_index(
        op.f("ix_staff_lifecycle_audit_events_subject_user_id"),
        table_name="staff_lifecycle_audit_events",
    )
    op.drop_index(
        op.f("ix_staff_lifecycle_audit_events_membership_id"),
        table_name="staff_lifecycle_audit_events",
    )
    op.drop_index(
        op.f("ix_staff_lifecycle_audit_events_invitation_id"),
        table_name="staff_lifecycle_audit_events",
    )
    op.drop_index(
        op.f("ix_staff_lifecycle_audit_events_event_type"),
        table_name="staff_lifecycle_audit_events",
    )
    op.drop_index(
        op.f("ix_staff_lifecycle_audit_events_created_at"),
        table_name="staff_lifecycle_audit_events",
    )
    op.drop_index(
        op.f("ix_staff_lifecycle_audit_events_actor_user_id"),
        table_name="staff_lifecycle_audit_events",
    )
    op.drop_table("staff_lifecycle_audit_events")
