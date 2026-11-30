import uuid
from datetime import datetime
from typing import Any, TYPE_CHECKING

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
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.support_queue import SupportQueue
    from app.models.ticket import Ticket


class TicketQueueEntry(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "ticket_queue_entries"
    __table_args__ = (
        CheckConstraint(
            "status IN ('waiting', 'assigned', 'cancelled')",
            name="ck_ticket_queue_entries_status",
        ),
        Index(
            "uq_ticket_queue_entries_one_waiting_ticket",
            "ticket_id",
            unique=True,
            postgresql_where=text("status = 'waiting'"),
        ),
        Index(
            "ix_ticket_queue_entries_waiting_order",
            "queue_id",
            "status",
            "priority_rank",
            "sla_risk_rank",
            "entered_at",
            "ticket_id",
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
    status: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="waiting",
        server_default="waiting",
        index=True,
    )
    required_support_role: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
        index=True,
    )
    priority_rank: Mapped[int] = mapped_column(
        nullable=False,
        default=2,
        server_default="2",
        index=True,
    )
    sla_risk_rank: Mapped[int] = mapped_column(
        nullable=False,
        default=0,
        server_default="0",
        index=True,
    )
    scheduling_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    assignment_method: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="automatic_queue",
        server_default="automatic_queue",
    )
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )
    entered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        index=True,
    )
    assigned_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    ticket: Mapped["Ticket"] = relationship()
    queue: Mapped["SupportQueue"] = relationship()
