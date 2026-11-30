import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.base import Base
from app.models.mixins import UUIDPrimaryKeyMixin


class StaffLifecycleEventType:
    EMPLOYEE_ROLE_CHANGED = "employee_role_changed"
    EMPLOYEE_DEACTIVATED = "employee_deactivated"
    EMPLOYEE_REACTIVATED = "employee_reactivated"
    INVITATION_CREATED = "invitation_created"
    INVITATION_REVOKED = "invitation_revoked"
    INVITATION_REISSUED = "invitation_reissued"
    INVITATION_ACCEPTED = "invitation_accepted"


class StaffLifecycleAuditEvent(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "staff_lifecycle_audit_events"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ("
            "'employee_role_changed', "
            "'employee_deactivated', "
            "'employee_reactivated', "
            "'invitation_created', "
            "'invitation_revoked', "
            "'invitation_reissued', "
            "'invitation_accepted'"
            ")",
            name="ck_staff_lifecycle_audit_events_type",
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    event_type: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        index=True,
    )
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    subject_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    membership_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenant_memberships.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    invitation_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("staff_invitations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    old_role: Mapped[str | None] = mapped_column(
        String(32),
        nullable=True,
    )
    new_role: Mapped[str | None] = mapped_column(
        String(32),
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
        server_default=func.now(),
        index=True,
    )
