import enum
import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Enum, ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.agent_run import AgentRun
    from app.models.message import Message
    from app.models.support_channel import SupportChannel
    from app.models.ticket import Ticket
    from app.models.user import User


class ConversationStatus(str, enum.Enum):
    ACTIVE = "active"
    PAUSED = "paused"
    RESOLVED = "resolved"
    ARCHIVED = "archived"


class ConversationChannel(str, enum.Enum):
    WEB_CHAT = "web_chat"
    EMAIL = "email"
    INTERNAL = "internal"
    WHATSAPP = "whatsapp"
    FACEBOOK_MESSENGER = "facebook_messenger"
    INSTAGRAM = "instagram"
    SHOPIFY = "shopify"
    WOOCOMMERCE = "woocommerce"
    API = "api"


class ConversationOwnerType(str, enum.Enum):
    AI = "ai"
    HUMAN = "human"
    UNASSIGNED = "unassigned"


class ConversationRuntimeState(str, enum.Enum):
    ACTIVE = "active"
    AI_WORKING = "ai_working"
    HUMAN_WORKING = "human_working"
    WAITING_CUSTOMER = "waiting_customer"
    WAITING_APPROVAL = "waiting_approval"
    HANDOFF_PENDING = "handoff_pending"
    RESOLVED = "resolved"


class Conversation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "conversations"

    ticket_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tickets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    status: Mapped[ConversationStatus] = mapped_column(
        Enum(
            ConversationStatus,
            name="conversation_status",
            values_callable=lambda enum_class: [
                member.value for member in enum_class
            ],
        ),
        nullable=False,
        default=ConversationStatus.ACTIVE,
        server_default=ConversationStatus.ACTIVE.value,
    )

    channel: Mapped[ConversationChannel] = mapped_column(
        Enum(
            ConversationChannel,
            name="conversation_channel",
            values_callable=lambda enum_class: [
                member.value for member in enum_class
            ],
        ),
        nullable=False,
        default=ConversationChannel.WEB_CHAT,
        server_default=ConversationChannel.WEB_CHAT.value,
    )

    support_channel_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("support_channels.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    last_message_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    owner_type: Mapped[ConversationOwnerType] = mapped_column(
        Enum(
            ConversationOwnerType,
            name="conversation_owner_type",
            values_callable=lambda enum_class: [
                member.value for member in enum_class
            ],
        ),
        nullable=False,
        default=ConversationOwnerType.UNASSIGNED,
        server_default=ConversationOwnerType.UNASSIGNED.value,
        index=True,
    )

    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    owner_agent_run_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("agent_runs.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    runtime_state: Mapped[ConversationRuntimeState] = mapped_column(
        Enum(
            ConversationRuntimeState,
            name="conversation_runtime_state",
            values_callable=lambda enum_class: [
                member.value for member in enum_class
            ],
        ),
        nullable=False,
        default=ConversationRuntimeState.ACTIVE,
        server_default=ConversationRuntimeState.ACTIVE.value,
        index=True,
    )

    ownership_changed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    handoff_reason: Mapped[str | None] = mapped_column(
        String(120),
        nullable=True,
    )

    handoff_target_queue_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("support_queues.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    handoff_requested_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    handoff_accepted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    ticket: Mapped["Ticket"] = relationship(
        back_populates="conversations",
    )

    messages: Mapped[list["Message"]] = relationship(
        back_populates="conversation",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="Message.created_at",
    )

    support_channel: Mapped["SupportChannel | None"] = relationship(
        back_populates="conversations",
    )

    owner_user: Mapped["User | None"] = relationship(
        foreign_keys=[owner_user_id],
    )

    owner_agent_run: Mapped["AgentRun | None"] = relationship(
        foreign_keys=[owner_agent_run_id],
    )

    @property
    def owner(self) -> dict[str, object]:
        if self.owner_type == ConversationOwnerType.AI:
            label = "SupGent AI"
        elif self.owner_type == ConversationOwnerType.HUMAN:
            loaded_owner = self.__dict__.get("owner_user")
            user_name = (
                loaded_owner.full_name
                if loaded_owner is not None
                else None
            )
            label = (
                f"{user_name} · Support"
                if user_name
                else "Support team"
            )
        else:
            label = "Support team"

        return {
            "type": self.owner_type,
            "user_id": self.owner_user_id,
            "agent_run_id": self.owner_agent_run_id,
            "changed_at": self.ownership_changed_at,
            "display_label": label,
        }

    @property
    def handoff(self) -> dict[str, object]:
        return {
            "pending": (
                self.runtime_state
                == ConversationRuntimeState.HANDOFF_PENDING
            ),
            "reason": self.handoff_reason,
            "target_queue_id": self.handoff_target_queue_id,
            "requested_at": self.handoff_requested_at,
            "accepted_at": self.handoff_accepted_at,
        }

    @property
    def ai_assistance_available(self) -> bool:
        return True

    @property
    def ai_activity(self) -> list[dict[str, object]]:
        return list(getattr(self, "_ai_activity", []) or [])
