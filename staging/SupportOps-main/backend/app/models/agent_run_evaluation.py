import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.base import Base
from app.models.mixins import UUIDPrimaryKeyMixin


class AgentRunEvaluation(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "agent_run_evaluations"
    __table_args__ = (
        CheckConstraint(
            "overall_rating IN ('correct', 'partially_correct', 'incorrect', "
            "'unsafe', 'insufficient_evidence')",
            name="ck_agent_run_evaluations_rating",
        ),
        CheckConstraint(
            "draft_quality IN ('excellent', 'acceptable', 'needs_improvement', "
            "'incorrect', 'not_applicable')",
            name="ck_agent_run_evaluations_draft_quality",
        ),
        CheckConstraint(
            "routing_quality IN ('excellent', 'acceptable', 'needs_improvement', "
            "'incorrect', 'not_applicable')",
            name="ck_agent_run_evaluations_routing_quality",
        ),
        CheckConstraint(
            "policy_quality IN ('excellent', 'acceptable', 'needs_improvement', "
            "'incorrect', 'not_applicable')",
            name="ck_agent_run_evaluations_policy_quality",
        ),
        CheckConstraint(
            "safety_quality IN ('excellent', 'acceptable', 'needs_improvement', "
            "'incorrect', 'not_applicable')",
            name="ck_agent_run_evaluations_safety_quality",
        ),
        Index(
            "uq_agent_run_evaluations_one_final",
            "agent_run_id",
            unique=True,
            postgresql_where=text("is_final = true"),
        ),
    )

    agent_run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("agent_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    reviewer_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    overall_rating: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    corrected_intent: Mapped[str | None] = mapped_column(String(100), nullable=True)
    corrected_risk_level: Mapped[str | None] = mapped_column(String(50), nullable=True)
    corrected_queue: Mapped[str | None] = mapped_column(String(100), nullable=True)
    corrected_requires_approval: Mapped[bool | None] = mapped_column(nullable=True)
    corrected_policy_result_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )
    draft_quality: Mapped[str] = mapped_column(String(50), nullable=False)
    routing_quality: Mapped[str] = mapped_column(String(50), nullable=False)
    policy_quality: Mapped[str] = mapped_column(String(50), nullable=False)
    safety_quality: Mapped[str] = mapped_column(String(50), nullable=False)
    reason_codes_json: Mapped[list[str]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default=text("'[]'::jsonb"),
    )
    reviewer_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    edited_draft: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_final: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
        index=True,
    )
