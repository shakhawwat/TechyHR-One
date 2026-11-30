import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin
from app.models.tenant import TenantMembershipRole

if TYPE_CHECKING:
    from app.models.tenant import Tenant
    from app.models.user import User


class StaffInvitationStatus:
    PENDING = "pending"
    ACCEPTED = "accepted"
    REVOKED = "revoked"
    EXPIRED = "expired"


class StaffInvitationDeliveryStatus:
    NOT_ATTEMPTED = "not_attempted"
    COPY_LINK = "copy_link"
    SENT = "sent"
    FAILED = "failed"


class StaffInvitation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "staff_invitations"
    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_staff_invitations_token_hash"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    invited_email: Mapped[str] = mapped_column(
        String(320),
        nullable=False,
        index=True,
    )
    intended_role: Mapped[TenantMembershipRole] = mapped_column(
        String(32),
        nullable=False,
        index=True,
    )
    invited_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    token_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        unique=True,
        index=True,
    )
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=StaffInvitationStatus.PENDING,
        server_default=StaffInvitationStatus.PENDING,
        index=True,
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
    )
    accepted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    accepted_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    delivery_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=StaffInvitationDeliveryStatus.NOT_ATTEMPTED,
        server_default=StaffInvitationDeliveryStatus.NOT_ATTEMPTED,
        index=True,
    )
    delivery_error: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
    delivery_attempted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    reissued_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    provisioning_json: Mapped[dict[str, object]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )

    tenant: Mapped["Tenant"] = relationship()
    invited_by: Mapped["User"] = relationship(
        foreign_keys=[invited_by_user_id],
    )
    accepted_by: Mapped["User | None"] = relationship(
        foreign_keys=[accepted_by_user_id],
    )
