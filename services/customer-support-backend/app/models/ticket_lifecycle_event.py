import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.base import Base
from app.models.mixins import UUIDPrimaryKeyMixin


class TicketLifecycleEvent(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "ticket_lifecycle_events"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ('status_changed', 'triaged', 'assigned', "
            "'work_started', 'waiting_for_customer', "
            "'waiting_for_approval', 'resolved', 'closed', 'reopened', "
            "'automatic_transition', 'manual_transition', "
            "'transition_rejected')",
            name="ck_ticket_lifecycle_events_type",
        ),
        CheckConstraint(
            "source IN ('manual', 'assignment', 'approval', "
            "'customer_message', 'agent_workflow', 'system')",
            name="ck_ticket_lifecycle_events_source",
        ),
    )

    ticket_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tickets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    from_status: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True,
    )
    to_status: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True,
    )
    event_type: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        index=True,
    )
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    source: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True,
    )
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolution_code: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )
    closure_reason: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
        index=True,
    )
