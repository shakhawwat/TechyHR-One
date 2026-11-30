from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


CALL_STATES = (
    "created",
    "ringing",
    "active",
    "completed",
    "failed",
    "cancelled",
    "transferring",
    "transferred",
)
CALL_EVENT_TYPES = (
    "session.created",
    "session.state_changed",
    "handover.requested",
    "pipeline.failed",
    "provider.callback",
)


class VoiceCallSession(Base):
    __tablename__ = "voice_call_sessions"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_voice_call_tenant_id"),
        CheckConstraint("direction IN ('inbound', 'outbound')", name="voice_call_direction"),
        CheckConstraint(
            "channel IN ('browser', 'sip', 'pstn', 'other')", name="voice_call_channel"
        ),
        CheckConstraint(
            "status IN ('created', 'ringing', 'active', 'completed', 'failed', "
            "'cancelled', 'transferring', 'transferred')",
            name="voice_call_status",
        ),
        CheckConstraint("language IN ('en', 'bn')", name="voice_call_language"),
        CheckConstraint(
            "initiated_by_kind IN ('employee', 'human_agent', 'external_customer', 'public_caller')",
            name="voice_call_initiator_kind",
        ),
        CheckConstraint("version > 0", name="voice_call_version_positive"),
        CheckConstraint(
            "ended_at IS NULL OR ended_at >= created_at", name="voice_call_ended_after_created"
        ),
        Index("ix_voice_calls_tenant_status", "tenant_id", "status"),
        Index("ix_voice_calls_tenant_created", "tenant_id", "created_at"),
        Index(
            "uq_voice_calls_tenant_provider_ref",
            "tenant_id",
            "provider",
            "provider_call_id",
            unique=True,
            postgresql_where=text("provider_call_id IS NOT NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
    )
    direction: Mapped[str] = mapped_column(String(16), nullable=False)
    channel: Mapped[str] = mapped_column(String(16), nullable=False)
    provider: Mapped[str | None] = mapped_column(String(64), nullable=True)
    provider_call_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    initiated_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    initiated_by_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    caller_ref: Mapped[str | None] = mapped_column(String(255), nullable=True)
    assigned_agent_ref: Mapped[str | None] = mapped_column(String(255), nullable=True)
    language: Mapped[str] = mapped_column(String(8), nullable=False)
    recording_consent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    transcription_consent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class VoiceCallEvent(Base):
    __tablename__ = "voice_call_events"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "call_id"],
            ["voice_call_sessions.tenant_id", "voice_call_sessions.id"],
            name="fk_voice_event_tenant_call",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "event_type IN ('session.created', 'session.state_changed', "
            "'handover.requested', 'pipeline.failed', 'provider.callback')",
            name="voice_event_type",
        ),
        CheckConstraint("jsonb_typeof(metadata) = 'object'", name="voice_event_metadata_object"),
        CheckConstraint("pg_column_size(metadata) <= 4096", name="voice_event_metadata_size"),
        CheckConstraint(
            "metadata - ARRAY['reason_code', 'transport', 'target_queue', 'language']::text[] = '{}'::jsonb",
            name="voice_event_metadata_keys",
        ),
        Index("ix_voice_events_tenant_call_created", "tenant_id", "call_id", "created_at"),
        Index(
            "uq_voice_events_tenant_call_source",
            "tenant_id",
            "call_id",
            "source_event_id",
            unique=True,
            postgresql_where=text("source_event_id IS NOT NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(nullable=False)
    call_id: Mapped[UUID] = mapped_column(nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    source_event_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    event_metadata: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSONB, nullable=False, default=dict, server_default="{}"
    )


class VoiceAgentSettings(Base):
    __tablename__ = "voice_agent_settings"

    tenant_id: Mapped[UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="RESTRICT"), primary_key=True
    )
    agent_name: Mapped[str] = mapped_column(String(100), default="TechyHR Voice Agent", nullable=False)
    greeting_en: Mapped[str] = mapped_column(
        String, default="Hello! Welcome to Techy Fellow. How can I help you today?", nullable=False
    )
    greeting_bn: Mapped[str] = mapped_column(
        String, default="হ্যালো! টেকি ফেলোতে আপনাকে স্বাগতম। আমি আপনাকে কীভাবে সাহায্য করতে পারি?", nullable=False
    )
    preferred_language: Mapped[str] = mapped_column(String(8), default="bn", nullable=False)
    stt_model: Mapped[str] = mapped_column(String(64), default="faster-whisper-small", nullable=False)
    llm_model: Mapped[str] = mapped_column(String(64), default="openai/gpt-oss-20b", nullable=False)
    tts_voice_en: Mapped[str] = mapped_column(String(64), default="en_US-hifi_tts_92-medium", nullable=False)
    tts_voice_bn: Mapped[str] = mapped_column(String(64), default="bn_BD-google-medium", nullable=False)
    max_output_tokens: Mapped[int] = mapped_column(Integer, default=96, nullable=False)
    silence_timeout_seconds: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    max_call_duration_seconds: Mapped[int] = mapped_column(Integer, default=600, nullable=False)
    escalation_behavior: Mapped[str] = mapped_column(String(32), default="human_transfer", nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class VoiceCallMetrics(Base):
    __tablename__ = "voice_call_metrics"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "call_id"],
            ["voice_call_sessions.tenant_id", "voice_call_sessions.id"],
            name="fk_voice_metrics_tenant_call",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "call_id", name="uq_voice_metrics_tenant_call"),
        Index("ix_voice_call_metrics_tenant_created", "tenant_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(nullable=False)
    call_id: Mapped[UUID] = mapped_column(nullable=False)
    handover_reason: Mapped[str | None] = mapped_column(String(100), nullable=True)
    matched_rule_id: Mapped[UUID | None] = mapped_column(nullable=True)
    assigned_extension: Mapped[str | None] = mapped_column(String(32), nullable=True)
    stt_latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    llm_latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tts_latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    prompt_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    completion_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    estimated_cost_usd: Mapped[float | None] = mapped_column(nullable=True)
    ai_turns_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    summary: Mapped[str | None] = mapped_column(nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
