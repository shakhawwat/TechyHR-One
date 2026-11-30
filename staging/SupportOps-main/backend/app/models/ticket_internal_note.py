from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.ticket import Ticket
    from app.models.user import User


class TicketInternalNote(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Staff-only internal note attached to a support ticket.

    Never exposed to customers.  Distinct from the customer-visible
    Message table.
    """

    __tablename__ = "ticket_internal_notes"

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

    body: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    is_edited: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
    )

    edited_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # Relationships (lazy-loaded; workspace service loads explicitly)
    ticket: Mapped["Ticket"] = relationship(back_populates="internal_notes")
    author: Mapped["User"] = relationship(foreign_keys=[author_user_id])

    __table_args__ = (
        Index(
            "ix_ticket_internal_notes_ticket_created",
            "ticket_id",
            "created_at",
        ),
    )
