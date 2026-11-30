import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.support_agent import SupportAgentProfile
    from app.models.support_queue import SupportQueue
    from app.models.ticket import Ticket
    from app.models.user import User


class TicketAssignment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "ticket_assignments"
    __table_args__ = (
        CheckConstraint(
            "assignment_source IN "
            "('manual', 'automatic', 'reassignment', "
            "'supervisor_override')",
            name="ck_ticket_assignments_source",
        ),
        CheckConstraint(
            "status IN ('active', 'released', 'reassigned')",
            name="ck_ticket_assignments_status",
        ),
    Index(
        "uq_ticket_assignments_one_active_ticket",
        "ticket_id",
        unique=True,
            postgresql_where=text("status = 'active'"),
        ),
    )

    ticket_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tickets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    queue_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("support_queues.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    agent_profile_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("support_agent_profiles.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    assigned_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    assignment_source: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True,
    )
    assignment_reason: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
    status: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="active",
        server_default="active",
        index=True,
    )
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    unassigned_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    ticket: Mapped["Ticket"] = relationship()
    queue: Mapped["SupportQueue"] = relationship(
        back_populates="assignments",
    )
    agent_profile: Mapped["SupportAgentProfile"] = relationship(
        back_populates="assignments",
    )
    assigned_by: Mapped["User | None"] = relationship()
