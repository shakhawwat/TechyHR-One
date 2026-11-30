"""add conversation runtime state

Revision ID: f9a0b1c2d3e4
Revises: e8f9a0b1c2d3
Create Date: 2026-08-24
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "f9a0b1c2d3e4"
down_revision: str | None = "e8f9a0b1c2d3"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


OWNER_ENUM = "conversation_owner_type"
RUNTIME_ENUM = "conversation_runtime_state"


def upgrade() -> None:
    owner_type = postgresql.ENUM(
        "ai",
        "human",
        "unassigned",
        name=OWNER_ENUM,
    )
    runtime_state = postgresql.ENUM(
        "active",
        "ai_working",
        "human_working",
        "waiting_customer",
        "waiting_approval",
        "handoff_pending",
        "resolved",
        name=RUNTIME_ENUM,
    )
    owner_type.create(op.get_bind(), checkfirst=True)
    runtime_state.create(op.get_bind(), checkfirst=True)

    op.add_column(
        "conversations",
        sa.Column(
            "owner_type",
            postgresql.ENUM(
                "ai",
                "human",
                "unassigned",
                name=OWNER_ENUM,
                create_type=False,
            ),
            nullable=False,
            server_default="unassigned",
        ),
    )
    op.add_column(
        "conversations",
        sa.Column(
            "owner_user_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
    )
    op.add_column(
        "conversations",
        sa.Column(
            "owner_agent_run_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
    )
    op.add_column(
        "conversations",
        sa.Column(
            "runtime_state",
            postgresql.ENUM(
                "active",
                "ai_working",
                "human_working",
                "waiting_customer",
                "waiting_approval",
                "handoff_pending",
                "resolved",
                name=RUNTIME_ENUM,
                create_type=False,
            ),
            nullable=False,
            server_default="active",
        ),
    )
    op.add_column(
        "conversations",
        sa.Column(
            "ownership_changed_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )
    op.add_column(
        "conversations",
        sa.Column("handoff_reason", sa.String(length=120), nullable=True),
    )
    op.add_column(
        "conversations",
        sa.Column(
            "handoff_target_queue_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
    )
    op.add_column(
        "conversations",
        sa.Column(
            "handoff_requested_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )
    op.add_column(
        "conversations",
        sa.Column(
            "handoff_accepted_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )

    op.create_index(
        "ix_conversations_owner_type",
        "conversations",
        ["owner_type"],
    )
    op.create_index(
        "ix_conversations_owner_user_id",
        "conversations",
        ["owner_user_id"],
    )
    op.create_index(
        "ix_conversations_owner_agent_run_id",
        "conversations",
        ["owner_agent_run_id"],
    )
    op.create_index(
        "ix_conversations_runtime_state",
        "conversations",
        ["runtime_state"],
    )
    op.create_index(
        "ix_conversations_handoff_target_queue_id",
        "conversations",
        ["handoff_target_queue_id"],
    )
    op.create_foreign_key(
        "fk_conversations_owner_user_id_users",
        "conversations",
        "users",
        ["owner_user_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_conversations_owner_agent_run_id_agent_runs",
        "conversations",
        "agent_runs",
        ["owner_agent_run_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_conversations_handoff_target_queue_id_support_queues",
        "conversations",
        "support_queues",
        ["handoff_target_queue_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_conversations_handoff_target_queue_id_support_queues",
        "conversations",
        type_="foreignkey",
    )
    op.drop_constraint(
        "fk_conversations_owner_agent_run_id_agent_runs",
        "conversations",
        type_="foreignkey",
    )
    op.drop_constraint(
        "fk_conversations_owner_user_id_users",
        "conversations",
        type_="foreignkey",
    )
    op.drop_index(
        "ix_conversations_handoff_target_queue_id",
        table_name="conversations",
    )
    op.drop_index(
        "ix_conversations_runtime_state",
        table_name="conversations",
    )
    op.drop_index(
        "ix_conversations_owner_agent_run_id",
        table_name="conversations",
    )
    op.drop_index(
        "ix_conversations_owner_user_id",
        table_name="conversations",
    )
    op.drop_index(
        "ix_conversations_owner_type",
        table_name="conversations",
    )
    op.drop_column("conversations", "handoff_accepted_at")
    op.drop_column("conversations", "handoff_requested_at")
    op.drop_column("conversations", "handoff_target_queue_id")
    op.drop_column("conversations", "handoff_reason")
    op.drop_column("conversations", "ownership_changed_at")
    op.drop_column("conversations", "runtime_state")
    op.drop_column("conversations", "owner_agent_run_id")
    op.drop_column("conversations", "owner_user_id")
    op.drop_column("conversations", "owner_type")
    postgresql.ENUM(name=RUNTIME_ENUM).drop(op.get_bind(), checkfirst=True)
    postgresql.ENUM(name=OWNER_ENUM).drop(op.get_bind(), checkfirst=True)
