import enum
from typing import TYPE_CHECKING

import uuid
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Enum,
    ForeignKey,
    Integer,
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
    from app.models.agent_queue_membership import AgentQueueMembership
    from app.models.tenant import Tenant
    from app.models.ticket_assignment import TicketAssignment


class QueueAIHandlingMode(str, enum.Enum):
    AI_ALLOWED = "ai_allowed"
    HUMAN_ONLY = "human_only"


class SupportQueue(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "support_queues"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "name",
            name="uq_support_queues_tenant_name",
        ),
        CheckConstraint(
            "name = lower(name)",
            name="ck_support_queues_name_lowercase",
        ),
        CheckConstraint(
            "max_active_assignments_per_agent IS NULL "
            "OR max_active_assignments_per_agent > 0",
            name="ck_support_queues_capacity_positive",
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="RESTRICT"),
        nullable=False,
        server_default=text("'00000000-0000-0000-0000-000000000001'::uuid"),
        index=True,
    )

    name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )
    display_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )
    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true",
        index=True,
    )
    requires_supervisor: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
    )
    ai_handling_mode: Mapped[QueueAIHandlingMode] = mapped_column(
        Enum(
            QueueAIHandlingMode,
            name="queue_ai_handling_mode",
            values_callable=lambda enum_class: [member.value for member in enum_class],
        ),
        nullable=False,
        default=QueueAIHandlingMode.AI_ALLOWED,
        server_default=QueueAIHandlingMode.AI_ALLOWED.value,
        index=True,
    )
    max_active_assignments_per_agent: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    memberships: Mapped[list["AgentQueueMembership"]] = relationship(
        back_populates="queue",
    )
    assignments: Mapped[list["TicketAssignment"]] = relationship(
        back_populates="queue",
    )
    tenant: Mapped["Tenant"] = relationship(
        back_populates="support_queues",
    )
