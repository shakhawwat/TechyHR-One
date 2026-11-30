import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String, Text, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base import Base
from app.models.mixins import UUIDPrimaryKeyMixin


class NotificationDeliveryAttempt(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "notification_delivery_attempts"
    __table_args__ = (
        CheckConstraint(
            "channel IN ('in_app')",
            name="ck_notification_delivery_attempts_channel",
        ),
        CheckConstraint(
            "status IN ('delivered', 'failed', 'suppressed')",
            name="ck_notification_delivery_attempts_status",
        ),
        CheckConstraint(
            "attempt_number > 0",
            name="ck_notification_delivery_attempts_number_positive",
        ),
    )

    notification_recipient_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("notification_recipients.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    channel: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="in_app",
        server_default="in_app",
    )
    attempt_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default="1",
    )
    status: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True,
    )
    error_code: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )
    error_message: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
    attempted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )

    notification_recipient: Mapped["NotificationRecipient"] = relationship(
        back_populates="delivery_attempts",
    )


from app.models.notification_recipient import NotificationRecipient  # noqa: E402
