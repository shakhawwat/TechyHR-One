"""Add tenant-secured AI jobs, drafts, and decisions.

Revision ID: 20261119_0006
Revises: 20261119_0005
"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "20261119_0006"
down_revision: str | None = "20261119_0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_message_tenant_conversation_id",
        "conversation_messages",
        ["tenant_id", "conversation_id", "id"],
    )
    op.create_table(
        "ai_processing_jobs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("incoming_message_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(16), server_default="pending", nullable=False),
        sa.Column("attempt_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("maximum_attempts", sa.Integer(), server_default="3", nullable=False),
        sa.Column("available_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("claimed_by", sa.String(128), nullable=True),
        sa.Column("last_error_code", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('pending','processing','completed','failed')", name="ai_job_status"),
        sa.CheckConstraint("attempt_count >= 0 AND attempt_count <= maximum_attempts", name="ai_job_attempts"),
        sa.CheckConstraint("maximum_attempts BETWEEN 1 AND 10", name="ai_job_maximum_attempts"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "conversation_id", "incoming_message_id"],
            ["conversation_messages.tenant_id", "conversation_messages.conversation_id", "conversation_messages.id"],
            name="fk_ai_job_incoming_message",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_ai_processing_jobs"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_ai_job_tenant_id"),
        sa.UniqueConstraint("tenant_id", "incoming_message_id", name="uq_ai_job_incoming_message"),
        sa.UniqueConstraint(
            "tenant_id", "id", "conversation_id", "incoming_message_id",
            name="uq_ai_job_tenant_conversation_message",
        ),
    )
    op.create_index(
        "ix_ai_jobs_tenant_claim",
        "ai_processing_jobs",
        ["tenant_id", "status", "available_at", "created_at"],
    )
    op.create_index(
        "ix_ai_jobs_tenant_conversation",
        "ai_processing_jobs",
        ["tenant_id", "conversation_id", "created_at"],
    )

    op.create_table(
        "ai_reply_drafts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("incoming_message_id", sa.Uuid(), nullable=False),
        sa.Column("job_id", sa.Uuid(), nullable=False),
        sa.Column("draft_body", sa.Text(), nullable=False),
        sa.Column("detected_language", sa.String(8), nullable=False),
        sa.Column("intent", sa.String(32), nullable=False),
        sa.Column("approval_status", sa.String(24), server_default="pending", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("char_length(draft_body) BETWEEN 1 AND 2000", name="ai_draft_body_size"),
        sa.CheckConstraint("approval_status IN ('pending','approved','rejected','not_applicable')", name="ai_draft_approval_status"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "job_id", "conversation_id", "incoming_message_id"],
            ["ai_processing_jobs.tenant_id", "ai_processing_jobs.id", "ai_processing_jobs.conversation_id", "ai_processing_jobs.incoming_message_id"],
            name="fk_ai_draft_job_context",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_ai_reply_drafts"),
        sa.UniqueConstraint("tenant_id", "incoming_message_id", name="uq_ai_draft_incoming_message"),
        sa.UniqueConstraint("tenant_id", "job_id", name="uq_ai_draft_job"),
    )
    op.create_index(
        "ix_ai_drafts_tenant_conversation",
        "ai_reply_drafts",
        ["tenant_id", "conversation_id", "created_at"],
    )

    op.create_table(
        "ai_agent_decisions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("job_id", sa.Uuid(), nullable=False),
        sa.Column("decision", sa.String(32), nullable=False),
        sa.Column("reason_code", sa.String(64), nullable=False),
        sa.Column("escalation_required", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("model_calls", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("decision IN ('draft','approved','clarification_needed','human_handoff')", name="ai_decision_value"),
        sa.CheckConstraint("model_calls BETWEEN 0 AND 3", name="ai_decision_model_calls"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "job_id"],
            ["ai_processing_jobs.tenant_id", "ai_processing_jobs.id"],
            name="fk_ai_decision_job",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_ai_agent_decisions"),
        sa.UniqueConstraint("tenant_id", "job_id", name="uq_ai_decision_job"),
    )

    tables = ("ai_processing_jobs", "ai_reply_drafts", "ai_agent_decisions")
    op.execute("GRANT SELECT, INSERT, UPDATE ON ai_processing_jobs, ai_reply_drafts TO techyhr_runtime")
    op.execute("GRANT SELECT, INSERT ON ai_agent_decisions TO techyhr_runtime")
    for table in tables:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"""
            CREATE POLICY {table}_tenant_isolation ON {table}
            USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
            WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
            """
        )


def downgrade() -> None:
    op.drop_table("ai_agent_decisions")
    op.drop_table("ai_reply_drafts")
    op.drop_table("ai_processing_jobs")
    op.drop_constraint(
        "uq_message_tenant_conversation_id", "conversation_messages", type_="unique"
    )
