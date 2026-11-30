"""add assignment management

Revision ID: a7c3f9e8d2b1
Revises: 5243b931ab93
Create Date: 2026-07-16 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "a7c3f9e8d2b1"
down_revision: Union[str, Sequence[str], None] = "5243b931ab93"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "support_queues",
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("display_name", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "is_active",
            sa.Boolean(),
            server_default="true",
            nullable=False,
        ),
        sa.Column(
            "requires_supervisor",
            sa.Boolean(),
            server_default="false",
            nullable=False,
        ),
        sa.Column(
            "max_active_assignments_per_agent",
            sa.Integer(),
            nullable=True,
        ),
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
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
        sa.CheckConstraint(
            "max_active_assignments_per_agent IS NULL "
            "OR max_active_assignments_per_agent > 0",
            name="ck_support_queues_capacity_positive",
        ),
        sa.CheckConstraint(
            "name = lower(name)",
            name="ck_support_queues_name_lowercase",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_index(
        op.f("ix_support_queues_is_active"),
        "support_queues",
        ["is_active"],
        unique=False,
    )
    op.create_index(
        op.f("ix_support_queues_name"),
        "support_queues",
        ["name"],
        unique=True,
    )

    op.create_table(
        "support_agent_profiles",
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column(
            "availability_status",
            sa.String(length=50),
            server_default="offline",
            nullable=False,
        ),
        sa.Column(
            "is_assignable",
            sa.Boolean(),
            server_default="true",
            nullable=False,
        ),
        sa.Column("max_active_assignments", sa.Integer(), nullable=True),
        sa.Column(
            "current_shift_started_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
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
        sa.CheckConstraint(
            "availability_status IN "
            "('offline', 'available', 'busy', 'away')",
            name="ck_support_agent_profiles_availability",
        ),
        sa.CheckConstraint(
            "max_active_assignments IS NULL "
            "OR max_active_assignments > 0",
            name="ck_support_agent_profiles_capacity_positive",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id"),
    )
    op.create_index(
        op.f("ix_support_agent_profiles_availability_status"),
        "support_agent_profiles",
        ["availability_status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_support_agent_profiles_is_assignable"),
        "support_agent_profiles",
        ["is_assignable"],
        unique=False,
    )
    op.create_index(
        op.f("ix_support_agent_profiles_user_id"),
        "support_agent_profiles",
        ["user_id"],
        unique=True,
    )

    op.create_table(
        "agent_queue_memberships",
        sa.Column(
            "agent_profile_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column(
            "queue_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column(
            "skill_level",
            sa.String(length=50),
            server_default="standard",
            nullable=False,
        ),
        sa.Column(
            "is_active",
            sa.Boolean(),
            server_default="true",
            nullable=False,
        ),
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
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
        sa.CheckConstraint(
            "skill_level IN "
            "('trainee', 'standard', 'senior', 'specialist')",
            name="ck_agent_queue_memberships_skill_level",
        ),
        sa.ForeignKeyConstraint(
            ["agent_profile_id"],
            ["support_agent_profiles.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["queue_id"],
            ["support_queues.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "agent_profile_id",
            "queue_id",
            name="uq_agent_queue_memberships_agent_queue",
        ),
    )
    op.create_index(
        op.f("ix_agent_queue_memberships_agent_profile_id"),
        "agent_queue_memberships",
        ["agent_profile_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_agent_queue_memberships_is_active"),
        "agent_queue_memberships",
        ["is_active"],
        unique=False,
    )
    op.create_index(
        op.f("ix_agent_queue_memberships_queue_id"),
        "agent_queue_memberships",
        ["queue_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_agent_queue_memberships_skill_level"),
        "agent_queue_memberships",
        ["skill_level"],
        unique=False,
    )

    op.create_table(
        "ticket_assignments",
        sa.Column(
            "ticket_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column(
            "queue_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column(
            "agent_profile_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column(
            "assigned_by_user_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
        sa.Column(
            "assignment_source",
            sa.String(length=50),
            nullable=False,
        ),
        sa.Column("assignment_reason", sa.Text(), nullable=True),
        sa.Column(
            "status",
            sa.String(length=50),
            server_default="active",
            nullable=False,
        ),
        sa.Column(
            "assigned_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "unassigned_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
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
        sa.CheckConstraint(
            "assignment_source IN "
            "('manual', 'automatic', 'reassignment', "
            "'supervisor_override')",
            name="ck_ticket_assignments_source",
        ),
        sa.CheckConstraint(
            "status IN ('active', 'released', 'reassigned')",
            name="ck_ticket_assignments_status",
        ),
        sa.ForeignKeyConstraint(
            ["agent_profile_id"],
            ["support_agent_profiles.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["assigned_by_user_id"],
            ["users.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["queue_id"],
            ["support_queues.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["ticket_id"],
            ["tickets.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_ticket_assignments_agent_profile_id"),
        "ticket_assignments",
        ["agent_profile_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_ticket_assignments_assigned_by_user_id"),
        "ticket_assignments",
        ["assigned_by_user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_ticket_assignments_assignment_source"),
        "ticket_assignments",
        ["assignment_source"],
        unique=False,
    )
    op.create_index(
        op.f("ix_ticket_assignments_queue_id"),
        "ticket_assignments",
        ["queue_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_ticket_assignments_status"),
        "ticket_assignments",
        ["status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_ticket_assignments_ticket_id"),
        "ticket_assignments",
        ["ticket_id"],
        unique=False,
    )
    op.create_index(
        "uq_ticket_assignments_one_active_ticket",
        "ticket_assignments",
        ["ticket_id"],
        unique=True,
        postgresql_where=sa.text("status = 'active'"),
    )

    op.create_table(
        "ticket_assignment_events",
        sa.Column(
            "ticket_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column(
            "assignment_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
        sa.Column("event_type", sa.String(length=100), nullable=False),
        sa.Column(
            "from_queue_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
        sa.Column(
            "to_queue_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
        sa.Column(
            "from_agent_profile_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
        sa.Column(
            "to_agent_profile_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
        sa.Column(
            "actor_user_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column(
            "metadata_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.CheckConstraint(
            "event_type IN "
            "('assigned', 'reassigned', 'unassigned', "
            "'automatic_assignment_failed', 'capacity_override', "
            "'supervisor_override')",
            name="ck_ticket_assignment_events_type",
        ),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            ["users.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["assignment_id"],
            ["ticket_assignments.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["from_agent_profile_id"],
            ["support_agent_profiles.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["from_queue_id"],
            ["support_queues.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["ticket_id"],
            ["tickets.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["to_agent_profile_id"],
            ["support_agent_profiles.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["to_queue_id"],
            ["support_queues.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_ticket_assignment_events_actor_user_id"),
        "ticket_assignment_events",
        ["actor_user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_ticket_assignment_events_assignment_id"),
        "ticket_assignment_events",
        ["assignment_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_ticket_assignment_events_created_at"),
        "ticket_assignment_events",
        ["created_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_ticket_assignment_events_event_type"),
        "ticket_assignment_events",
        ["event_type"],
        unique=False,
    )
    op.create_index(
        op.f("ix_ticket_assignment_events_ticket_id"),
        "ticket_assignment_events",
        ["ticket_id"],
        unique=False,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(
        op.f("ix_ticket_assignment_events_ticket_id"),
        table_name="ticket_assignment_events",
    )
    op.drop_index(
        op.f("ix_ticket_assignment_events_event_type"),
        table_name="ticket_assignment_events",
    )
    op.drop_index(
        op.f("ix_ticket_assignment_events_created_at"),
        table_name="ticket_assignment_events",
    )
    op.drop_index(
        op.f("ix_ticket_assignment_events_assignment_id"),
        table_name="ticket_assignment_events",
    )
    op.drop_index(
        op.f("ix_ticket_assignment_events_actor_user_id"),
        table_name="ticket_assignment_events",
    )
    op.drop_table("ticket_assignment_events")

    op.drop_index(
        "uq_ticket_assignments_one_active_ticket",
        table_name="ticket_assignments",
    )
    op.drop_index(
        op.f("ix_ticket_assignments_ticket_id"),
        table_name="ticket_assignments",
    )
    op.drop_index(
        op.f("ix_ticket_assignments_status"),
        table_name="ticket_assignments",
    )
    op.drop_index(
        op.f("ix_ticket_assignments_queue_id"),
        table_name="ticket_assignments",
    )
    op.drop_index(
        op.f("ix_ticket_assignments_assignment_source"),
        table_name="ticket_assignments",
    )
    op.drop_index(
        op.f("ix_ticket_assignments_assigned_by_user_id"),
        table_name="ticket_assignments",
    )
    op.drop_index(
        op.f("ix_ticket_assignments_agent_profile_id"),
        table_name="ticket_assignments",
    )
    op.drop_table("ticket_assignments")

    op.drop_index(
        op.f("ix_agent_queue_memberships_skill_level"),
        table_name="agent_queue_memberships",
    )
    op.drop_index(
        op.f("ix_agent_queue_memberships_queue_id"),
        table_name="agent_queue_memberships",
    )
    op.drop_index(
        op.f("ix_agent_queue_memberships_is_active"),
        table_name="agent_queue_memberships",
    )
    op.drop_index(
        op.f("ix_agent_queue_memberships_agent_profile_id"),
        table_name="agent_queue_memberships",
    )
    op.drop_table("agent_queue_memberships")

    op.drop_index(
        op.f("ix_support_agent_profiles_user_id"),
        table_name="support_agent_profiles",
    )
    op.drop_index(
        op.f("ix_support_agent_profiles_is_assignable"),
        table_name="support_agent_profiles",
    )
    op.drop_index(
        op.f("ix_support_agent_profiles_availability_status"),
        table_name="support_agent_profiles",
    )
    op.drop_table("support_agent_profiles")

    op.drop_index(
        op.f("ix_support_queues_name"),
        table_name="support_queues",
    )
    op.drop_index(
        op.f("ix_support_queues_is_active"),
        table_name="support_queues",
    )
    op.drop_table("support_queues")
