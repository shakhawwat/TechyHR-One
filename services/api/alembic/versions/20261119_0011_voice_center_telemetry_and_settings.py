"""Add voice agent settings and call telemetry tables with forced RLS.

Revision ID: 20261119_0011
Revises: 20261119_0010
"""
from collections.abc import Sequence
from alembic import op
import sqlalchemy as sa

revision: str = "20261119_0011"
down_revision: str | None = "20261119_0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "voice_agent_settings",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("agent_name", sa.String(100), server_default="TechyHR Voice Agent", nullable=False),
        sa.Column("greeting_en", sa.Text(), server_default="Hello! Welcome to Techy Fellow. How can I help you today?", nullable=False),
        sa.Column("greeting_bn", sa.Text(), server_default="হ্যালো! টেকি ফেলোতে আপনাকে স্বাগতম। আমি আপনাকে কীভাবে সাহায্য করতে পারি?", nullable=False),
        sa.Column("preferred_language", sa.String(8), server_default="bn", nullable=False),
        sa.Column("stt_model", sa.String(64), server_default="faster-whisper-small", nullable=False),
        sa.Column("llm_model", sa.String(64), server_default="openai/gpt-oss-20b", nullable=False),
        sa.Column("tts_voice_en", sa.String(64), server_default="en_US-hifi_tts_92-medium", nullable=False),
        sa.Column("tts_voice_bn", sa.String(64), server_default="bn_BD-google-medium", nullable=False),
        sa.Column("max_output_tokens", sa.Integer(), server_default="96", nullable=False),
        sa.Column("silence_timeout_seconds", sa.Integer(), server_default="10", nullable=False),
        sa.Column("max_call_duration_seconds", sa.Integer(), server_default="600", nullable=False),
        sa.Column("escalation_behavior", sa.String(32), server_default="human_transfer", nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], name="fk_voice_agent_settings_tenant", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("tenant_id", name="pk_voice_agent_settings"),
    )

    op.create_table(
        "voice_call_metrics",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("call_id", sa.Uuid(), nullable=False),
        sa.Column("handover_reason", sa.String(100), nullable=True),
        sa.Column("matched_rule_id", sa.Uuid(), nullable=True),
        sa.Column("assigned_extension", sa.String(32), nullable=True),
        sa.Column("stt_latency_ms", sa.Integer(), nullable=True),
        sa.Column("llm_latency_ms", sa.Integer(), nullable=True),
        sa.Column("tts_latency_ms", sa.Integer(), nullable=True),
        sa.Column("total_latency_ms", sa.Integer(), nullable=True),
        sa.Column("prompt_tokens", sa.Integer(), nullable=True),
        sa.Column("completion_tokens", sa.Integer(), nullable=True),
        sa.Column("total_tokens", sa.Integer(), nullable=True),
        sa.Column("estimated_cost_usd", sa.Numeric(12, 8), nullable=True),
        sa.Column("ai_turns_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("error_code", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], name="fk_voice_metrics_tenant", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["tenant_id", "call_id"], ["voice_call_sessions.tenant_id", "voice_call_sessions.id"], name="fk_voice_metrics_tenant_call", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_voice_call_metrics"),
        sa.UniqueConstraint("tenant_id", "call_id", name="uq_voice_metrics_tenant_call"),
    )
    op.create_index("ix_voice_call_metrics_tenant_created", "voice_call_metrics", ["tenant_id", "created_at"])

    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON voice_agent_settings TO techyhr_runtime")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON voice_call_metrics TO techyhr_runtime")

    for table in ("voice_agent_settings", "voice_call_metrics"):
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
    op.drop_table("voice_call_metrics")
    op.drop_table("voice_agent_settings")
