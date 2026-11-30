import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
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
    from app.models.user import User


class SupportAgentProfile(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "support_agent_profiles"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "user_id",
            name="uq_support_agent_profiles_tenant_user",
        ),
        CheckConstraint(
            "availability_status IN "
            "('offline', 'available', 'busy', 'away')",
            name="ck_support_agent_profiles_availability",
        ),
        CheckConstraint(
            "max_active_assignments IS NULL "
            "OR max_active_assignments > 0",
            name="ck_support_agent_profiles_capacity_positive",
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="RESTRICT"),
        nullable=False,
        server_default=text("'00000000-0000-0000-0000-000000000001'::uuid"),
        index=True,
    )
    availability_status: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="offline",
        server_default="offline",
        index=True,
    )
    is_assignable: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true",
        index=True,
    )
    max_active_assignments: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )
    current_shift_started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    user: Mapped["User"] = relationship()
    tenant: Mapped["Tenant"] = relationship(
        back_populates="support_agent_profiles",
    )
    memberships: Mapped[list["AgentQueueMembership"]] = relationship(
        back_populates="agent_profile",
    )
    assignments: Mapped[list["TicketAssignment"]] = relationship(
        back_populates="agent_profile",
    )
