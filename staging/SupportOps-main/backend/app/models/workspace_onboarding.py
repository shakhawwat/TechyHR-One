import enum
import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.tenant import Tenant


class WorkspaceOnboardingStatus(
    str,
    enum.Enum,
):
    IN_PROGRESS = "in_progress"
    READY = "ready"
    COMPLETED = "completed"


class WorkspaceOnboarding(
    UUIDPrimaryKeyMixin,
    TimestampMixin,
    Base,
):
    __tablename__ = "workspace_onboarding"
    __table_args__ = (
        UniqueConstraint("tenant_id", name="uq_workspace_onboarding_tenant_id"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "tenants.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        unique=True,
        index=True,
    )

    status: Mapped[WorkspaceOnboardingStatus] = mapped_column(
        Enum(
            WorkspaceOnboardingStatus,
            name="workspace_onboarding_status",
            values_callable=lambda enum_class: [member.value for member in enum_class],
        ),
        nullable=False,
        default=WorkspaceOnboardingStatus.IN_PROGRESS,
        server_default=WorkspaceOnboardingStatus.IN_PROGRESS.value,
        index=True,
    )

    current_step: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="company",
        server_default="company",
    )

    team_step_skipped: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )

    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    tenant: Mapped["Tenant"] = relationship(
        back_populates="onboarding",
    )
