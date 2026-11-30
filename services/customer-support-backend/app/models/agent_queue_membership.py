import uuid
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.support_agent import SupportAgentProfile
    from app.models.support_queue import SupportQueue


class AgentQueueMembership(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "agent_queue_memberships"
    __table_args__ = (
        UniqueConstraint(
            "agent_profile_id",
            "queue_id",
            name="uq_agent_queue_memberships_agent_queue",
        ),
        CheckConstraint(
            "skill_level IN "
            "('trainee', 'standard', 'senior', 'specialist')",
            name="ck_agent_queue_memberships_skill_level",
        ),
        CheckConstraint(
            "responsibility_type IN ('primary', 'secondary', 'fallback')",
            name="ck_agent_queue_memberships_responsibility_type",
        ),
    )

    agent_profile_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("support_agent_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    queue_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("support_queues.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    skill_level: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="standard",
        server_default="standard",
        index=True,
    )
    responsibility_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="secondary",
        server_default="secondary",
        index=True,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true",
        index=True,
    )

    agent_profile: Mapped["SupportAgentProfile"] = relationship(
        back_populates="memberships",
    )
    queue: Mapped["SupportQueue"] = relationship(
        back_populates="memberships",
    )
