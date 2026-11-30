import enum
import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.support_queue import SupportQueue
    from app.models.tenant import Tenant


class AIAutonomyLevel(str, enum.Enum):
    SUGGEST_ONLY = "suggest_only"
    DRAFT = "draft"
    APPROVAL_GATED = "approval_gated"
    AUTONOMOUS = "autonomous"


class WorkspaceAISettings(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "workspace_ai_settings"
    __table_args__ = (UniqueConstraint("tenant_id"),)

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    display_name: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
        default="SupGent AI",
        server_default="SupGent AI",
    )
    enabled_for_new_conversations: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )
    default_autonomy_level: Mapped[AIAutonomyLevel] = mapped_column(
        Enum(
            AIAutonomyLevel,
            name="ai_autonomy_level",
            values_callable=lambda enum_class: [member.value for member in enum_class],
        ),
        nullable=False,
        default=AIAutonomyLevel.APPROVAL_GATED,
        server_default=AIAutonomyLevel.APPROVAL_GATED.value,
        index=True,
    )
    tone: Mapped[str] = mapped_column(
        String(80),
        nullable=False,
        default="professional",
        server_default="professional",
    )
    primary_language: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        default="English",
        server_default="English",
    )
    response_style: Mapped[str] = mapped_column(
        String(80),
        nullable=False,
        default="concise",
        server_default="concise",
    )
    require_citations_when_available: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )
    max_tool_iterations: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=5,
        server_default="5",
    )
    max_runtime_seconds: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=60,
        server_default="60",
    )
    allow_proactive_messages: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )
    master_ai_state_acknowledged_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    configured_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        index=True,
    )

    tenant: Mapped["Tenant"] = relationship(
        back_populates="ai_settings",
    )


class WorkspaceAIActionPolicy(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "workspace_ai_action_policies"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "action_type",
            name="uq_workspace_ai_action_policies_tenant_action",
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    action_type: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        index=True,
    )
    autonomy_level: Mapped[AIAutonomyLevel] = mapped_column(
        Enum(
            AIAutonomyLevel,
            name="ai_autonomy_level",
            values_callable=lambda enum_class: [member.value for member in enum_class],
        ),
        nullable=False,
        default=AIAutonomyLevel.APPROVAL_GATED,
        server_default=AIAutonomyLevel.APPROVAL_GATED.value,
        index=True,
    )
    is_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )
    approval_required: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )
    approval_threshold: Mapped[float | None] = mapped_column(
        Numeric(5, 4),
        nullable=True,
    )

    tenant: Mapped["Tenant"] = relationship(
        back_populates="ai_action_policies",
    )


class HandoffPolicy(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "handoff_policies"
    __table_args__ = (UniqueConstraint("tenant_id"),)

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )
    handoff_on_customer_request: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )
    handoff_on_tool_failure: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )
    handoff_on_ai_error: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )
    handoff_on_approval_required: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )
    low_confidence_threshold: Mapped[float] = mapped_column(
        Numeric(5, 4),
        nullable=False,
        default=0.65,
        server_default="0.65",
    )
    default_queue_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("support_queues.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    configured_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        index=True,
    )
    notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    tenant: Mapped["Tenant"] = relationship(
        back_populates="handoff_policy",
    )
    default_queue: Mapped["SupportQueue | None"] = relationship()
