import uuid
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Text, Integer

from app.core.base import Base
from app.models.mixins import TimestampMixin

if TYPE_CHECKING:
    from app.models.customer import Customer
    from app.models.ticket import Ticket


class CustomerFeedback(Base, TimestampMixin):
    __tablename__ = "customer_feedback"
    __table_args__ = (
        UniqueConstraint(
            "ticket_id",
            "customer_id",
            name="uq_customer_feedback_ticket_customer",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=uuid.uuid4,
    )

    ticket_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tickets.id", ondelete="CASCADE"),
        index=True,
    )

    customer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("customers.id", ondelete="CASCADE"),
        index=True,
    )

    rating: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    comment: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    ticket: Mapped["Ticket"] = relationship(
        "Ticket",
        back_populates="feedback",
    )

    customer: Mapped["Customer"] = relationship(
        "Customer",
        back_populates="feedback",
    )
