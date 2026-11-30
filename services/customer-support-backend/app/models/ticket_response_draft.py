from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.agent_run import AgentRun
    from app.models.approval_request import ApprovalRequest
    from app.models.message import Message
    from app.models.ticket import Ticket
    from app.models.user import User


class TicketResponseDraftStatus(str, enum.Enum):
    DRAFT = "draft"
    VALIDATED = "validated"
    BLOCKED = "blocked"
    SENT = "sent"
    DISCARDED = "discarded"


class TicketResponseDraft(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Editable response draft created by a human agent based on AI suggestion."""

    __tablename__ = "ticket_response_drafts"

    ticket_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tickets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    author_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    source_agent_run_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("agent_runs.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    approval_request_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("approval_requests.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    sent_message_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("messages.id", ondelete="SET NULL"),
        nullable=True,
    )

    original_ai_text: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    current_text: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    status: Mapped[TicketResponseDraftStatus] = mapped_column(
        Enum(TicketResponseDraftStatus, name="ticketresponsedraftstatus"),
        nullable=False,
        default=TicketResponseDraftStatus.DRAFT,
    )

    sent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default="1",
    )

    # Relationships
    ticket: Mapped["Ticket"] = relationship(
        back_populates="response_drafts",
    )
    author: Mapped["User"] = relationship()
    source_agent_run: Mapped["AgentRun | None"] = relationship()
    approval_request: Mapped["ApprovalRequest | None"] = relationship()
    sent_message: Mapped["Message | None"] = relationship()

    __table_args__ = (
        Index(
            "ix_ticket_response_drafts_ticket_status",
            "ticket_id",
            "status",
        ),
    )
