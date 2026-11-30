import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.notification import Notification
    from app.models.notification_delivery_attempt import (
        NotificationDeliveryAttempt,
    )
    from app.models.user import User


class NotificationRecipient(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "notification_recipients"
    __table_args__ = (
        UniqueConstraint(
            "notification_id",
            "user_id",
            name="uq_notification_recipients_notification_user",
        ),
        CheckConstraint(
            "recipient_type IN ('direct', 'queue_member', 'supervisor', "
            "'admin', 'assigned_agent')",
            name="ck_notification_recipients_type",
        ),
        CheckConstraint(
            "delivery_status IN ('pending', 'delivered', 'failed', "
            "'suppressed')",
            name="ck_notification_recipients_delivery_status",
        ),
    )

    notification_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("notifications.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    recipient_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True,
    )
    delivery_status: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="pending",
        server_default="pending",
        index=True,
    )
    read_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        index=True,
    )
    acknowledged_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        index=True,
    )
    dismissed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        index=True,
    )

    notification: Mapped["Notification"] = relationship(
        back_populates="recipients",
    )
    user: Mapped["User"] = relationship()
    delivery_attempts: Mapped[list["NotificationDeliveryAttempt"]] = (
        relationship(
            back_populates="notification_recipient",
            cascade="all, delete-orphan",
            passive_deletes=True,
        )
    )
