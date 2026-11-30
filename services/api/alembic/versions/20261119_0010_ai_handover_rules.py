"""Add tenant-scoped AI handover rules and graph conversation state.

Revision ID: 20261119_0010
Revises: 20261119_0009
"""
from collections.abc import Sequence
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "20261119_0010"
down_revision: str | None = "20261119_0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

def upgrade() -> None:
    op.create_table(
        "ai_handover_rules",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), server_default="", nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False),
        sa.Column("match_type", sa.String(32), nullable=False),
        sa.Column("match_conditions", postgresql.JSONB(), nullable=False),
        sa.Column("action", sa.String(32), server_default="human_handoff", nullable=False),
        sa.Column("target_department", sa.String(100), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("updated_by", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("priority BETWEEN 1 AND 10000", name="ck_ai_handover_rule_priority"),
        sa.CheckConstraint("version >= 1", name="ck_ai_handover_rule_version"),
        sa.CheckConstraint("match_type IN ('intent','keywords','semantic','context','human_request','sensitive','repeated_failure','department')", name="ck_ai_handover_rule_match_type"),
        sa.CheckConstraint("action IN ('human_handoff','pause_ai','continue_ai','assign_agent','clarification_needed','trigger_workflow')", name="ck_ai_handover_rule_action"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], name="fk_ai_handover_rules_tenant", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["tenant_id", "created_by"], ["tenant_memberships.tenant_id", "tenant_memberships.user_id"], name="fk_ai_handover_rules_creator", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["tenant_id", "updated_by"], ["tenant_memberships.tenant_id", "tenant_memberships.user_id"], name="fk_ai_handover_rules_updater", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_ai_handover_rule_tenant_id"),
        sa.UniqueConstraint("tenant_id", "name", name="uq_ai_handover_rule_name"),
    )
    op.create_index("ix_ai_handover_rules_evaluation", "ai_handover_rules", ["tenant_id", "enabled", "priority"])
    op.create_table(
        "ai_conversation_graph_state",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("checkpoint_key", sa.String(80), nullable=False),
        sa.Column("last_intent", sa.String(64), nullable=True),
        sa.Column("unresolved_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("failure_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("last_rule_id", sa.Uuid(), nullable=True),
        sa.Column("last_summary", sa.Text(), nullable=True),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("unresolved_count BETWEEN 0 AND 100", name="ck_ai_graph_unresolved_count"),
        sa.CheckConstraint("failure_count BETWEEN 0 AND 100", name="ck_ai_graph_failure_count"),
        sa.ForeignKeyConstraint(["tenant_id", "conversation_id"], ["customer_conversations.tenant_id", "customer_conversations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id", "last_rule_id"], ["ai_handover_rules.tenant_id", "ai_handover_rules.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("tenant_id", "conversation_id"),
        sa.UniqueConstraint("checkpoint_key", name="uq_ai_graph_checkpoint_key"),
    )
    for table in ("ai_handover_rules", "ai_conversation_graph_state"):
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO techyhr_runtime")
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY {table}_tenant_isolation ON {table} USING (tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid) WITH CHECK (tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid)")

def downgrade() -> None:
    op.drop_table("ai_conversation_graph_state")
    op.drop_table("ai_handover_rules")
