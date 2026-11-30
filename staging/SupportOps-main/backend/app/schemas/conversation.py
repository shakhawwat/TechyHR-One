from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.conversation import (
    ConversationChannel,
    ConversationOwnerType,
    ConversationRuntimeState,
    ConversationStatus,
)
from app.schemas.common import EntitySchema
from app.schemas.message import MessageRead


class ConversationCreate(BaseModel):
    ticket_id: UUID
    channel: ConversationChannel = ConversationChannel.WEB_CHAT
    support_channel_id: UUID | None = None


class ConversationUpdate(BaseModel):
    status: ConversationStatus | None = None


class ConversationOwnerRead(BaseModel):
    type: ConversationOwnerType
    user_id: UUID | None = None
    agent_run_id: UUID | None = None
    changed_at: datetime | None = None
    display_label: str


class ConversationHandoffRead(BaseModel):
    pending: bool
    reason: str | None = None
    target_queue_id: UUID | None = None
    requested_at: datetime | None = None
    accepted_at: datetime | None = None


class AIActivityRead(BaseModel):
    event_type: str
    label: str
    agent_run_id: UUID | None = None
    agent_step_id: UUID | None = None
    occurred_at: datetime


class ConversationRuntimeRead(BaseModel):
    owner: ConversationOwnerRead
    runtime_state: ConversationRuntimeState
    ai_assistance_available: bool
    handoff: ConversationHandoffRead
    ai_activity: list[AIActivityRead] = Field(default_factory=list)


class ConversationTransitionRead(BaseModel):
    conversation: "ConversationRead"
    runtime: ConversationRuntimeRead


class ConversationRead(EntitySchema):
    ticket_id: UUID
    support_channel_id: UUID | None
    status: ConversationStatus
    channel: ConversationChannel
    last_message_at: datetime | None
    owner: ConversationOwnerRead
    runtime_state: ConversationRuntimeState
    ai_assistance_available: bool
    handoff: ConversationHandoffRead
    ai_activity: list[AIActivityRead] = Field(default_factory=list)
    messages: list[MessageRead] = Field(default_factory=list)
