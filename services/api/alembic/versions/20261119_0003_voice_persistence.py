"""Add tenant-secured voice call persistence.

Revision ID: 20261119_0003
Revises: 20261119_0002
"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "20261119_0003"
down_revision: str | None = "20261119_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "voice_call_sessions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("direction", sa.String(16), nullable=False),
        sa.Column("channel", sa.String(16), nullable=False),
        sa.Column("provider", sa.String(64), nullable=True),
        sa.Column("provider_call_id", sa.String(255), nullable=True),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("initiated_by", sa.String(255), nullable=True),
        sa.Column("initiated_by_kind", sa.String(32), nullable=False),
        sa.Column("caller_ref", sa.String(255), nullable=True),
        sa.Column("assigned_agent_ref", sa.String(255), nullable=True),
        sa.Column("language", sa.String(8), nullable=False),
        sa.Column("recording_consent", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("transcription_consent", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("direction IN ('inbound', 'outbound')", name="ck_voice_call_sessions_voice_call_direction"),
        sa.CheckConstraint("channel IN ('browser', 'sip', 'pstn', 'other')", name="ck_voice_call_sessions_voice_call_channel"),
        sa.CheckConstraint("status IN ('created', 'ringing', 'active', 'completed', 'failed', 'cancelled', 'transferring', 'transferred')", name="ck_voice_call_sessions_voice_call_status"),
        sa.CheckConstraint("language IN ('en', 'bn')", name="ck_voice_call_sessions_voice_call_language"),
        sa.CheckConstraint("initiated_by_kind IN ('employee', 'human_agent', 'external_customer', 'public_caller')", name="ck_voice_call_sessions_voice_call_initiator_kind"),
        sa.CheckConstraint("version > 0", name="ck_voice_call_sessions_voice_call_version_positive"),
        sa.CheckConstraint("ended_at IS NULL OR ended_at >= created_at", name="ck_voice_call_sessions_voice_call_ended_after_created"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], name="fk_voice_call_sessions_tenant_id_tenants", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_voice_call_sessions"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_voice_call_tenant_id"),
    )
    op.create_index("ix_voice_calls_tenant_status", "voice_call_sessions", ["tenant_id", "status"])
    op.create_index("ix_voice_calls_tenant_created", "voice_call_sessions", ["tenant_id", "created_at"])
    op.create_index(
        "uq_voice_calls_tenant_provider_ref",
        "voice_call_sessions",
        ["tenant_id", "provider", "provider_call_id"],
        unique=True,
        postgresql_where=sa.text("provider_call_id IS NOT NULL"),
    )

    op.create_table(
        "voice_call_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("call_id", sa.Uuid(), nullable=False),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("source_event_id", sa.String(255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("metadata", postgresql.JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.CheckConstraint("event_type IN ('session.created', 'session.state_changed', 'handover.requested', 'pipeline.failed', 'provider.callback')", name="ck_voice_call_events_voice_event_type"),
        sa.CheckConstraint("jsonb_typeof(metadata) = 'object'", name="ck_voice_call_events_voice_event_metadata_object"),
        sa.CheckConstraint("pg_column_size(metadata) <= 4096", name="ck_voice_call_events_voice_event_metadata_size"),
        sa.CheckConstraint("metadata - ARRAY['reason_code', 'transport', 'target_queue', 'language']::text[] = '{}'::jsonb", name="ck_voice_call_events_voice_event_metadata_keys"),
        sa.ForeignKeyConstraint(["tenant_id", "call_id"], ["voice_call_sessions.tenant_id", "voice_call_sessions.id"], name="fk_voice_event_tenant_call", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_voice_call_events"),
    )
    op.create_index("ix_voice_events_tenant_call_created", "voice_call_events", ["tenant_id", "call_id", "created_at"])
    op.create_index(
        "uq_voice_events_tenant_call_source",
        "voice_call_events",
        ["tenant_id", "call_id", "source_event_id"],
        unique=True,
        postgresql_where=sa.text("source_event_id IS NOT NULL"),
    )

    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON voice_call_sessions TO techyhr_runtime")
    op.execute("GRANT SELECT, INSERT ON voice_call_events TO techyhr_runtime")
    for table in ("voice_call_sessions", "voice_call_events"):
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
    op.drop_table("voice_call_events")
    op.drop_table("voice_call_sessions")
