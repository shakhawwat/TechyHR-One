import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class MessageCommittedEvent(BaseModel):
    event_id: uuid.UUID
    event_type: Literal["message.committed"]
    ticket_id: uuid.UUID
    conversation_id: uuid.UUID
    message_id: uuid.UUID
    occurred_at: datetime


class PresenceChangedEvent(BaseModel):
    event_id: uuid.UUID
    event_type: Literal["presence.changed"]
    ticket_id: uuid.UUID
    actor_role: Literal["customer", "support"]
    presence: Literal["online", "offline"]
    occurred_at: datetime


class TypingEvent(BaseModel):
    event_id: uuid.UUID
    event_type: Literal["typing.started", "typing.stopped"]
    ticket_id: uuid.UUID
    actor_role: Literal["customer", "support"]
    is_typing: bool
    expires_at: datetime
    occurred_at: datetime


class ReceiptEvent(BaseModel):
    event_id: uuid.UUID
    event_type: Literal["message.delivered", "message.read"]
    ticket_id: uuid.UUID
    conversation_id: uuid.UUID
    message_id: uuid.UUID
    receipt: Literal["delivered", "read"]
    occurred_at: datetime


class ConversationOwnerChangedEvent(BaseModel):
    event_id: uuid.UUID
    event_type: Literal["conversation.owner_changed"]
    ticket_id: uuid.UUID
    conversation_id: uuid.UUID
    owner_type: Literal["ai", "human", "unassigned"]
    owner_user_id: uuid.UUID | None = None
    owner_agent_run_id: uuid.UUID | None = None
    occurred_at: datetime


class ConversationStateChangedEvent(BaseModel):
    event_id: uuid.UUID
    event_type: Literal["conversation.state_changed"]
    ticket_id: uuid.UUID
    conversation_id: uuid.UUID
    runtime_state: Literal[
        "active",
        "ai_working",
        "human_working",
        "waiting_customer",
        "waiting_approval",
        "handoff_pending",
        "resolved",
    ]
    occurred_at: datetime


class HandoffRequestedEvent(BaseModel):
    event_id: uuid.UUID
    event_type: Literal["handoff.requested"]
    ticket_id: uuid.UUID
    conversation_id: uuid.UUID
    reason: str | None = None
    target_queue_id: uuid.UUID | None = None
    occurred_at: datetime


class HandoffAcceptedEvent(BaseModel):
    event_id: uuid.UUID
    event_type: Literal["handoff.accepted"]
    ticket_id: uuid.UUID
    conversation_id: uuid.UUID
    owner_user_id: uuid.UUID
    occurred_at: datetime


class HumanJoinedEvent(BaseModel):
    event_id: uuid.UUID
    event_type: Literal["human.joined"]
    ticket_id: uuid.UUID
    conversation_id: uuid.UUID
    user_id: uuid.UUID
    occurred_at: datetime


class AIActivityEvent(BaseModel):
    event_id: uuid.UUID
    event_type: Literal[
        "ai.started",
        "ai.step_started",
        "ai.step_completed",
        "ai.waiting_approval",
        "ai.blocked",
        "ai.completed",
        "ai.handoff_requested",
    ]
    ticket_id: uuid.UUID
    conversation_id: uuid.UUID
    label: str
    agent_run_id: uuid.UUID | None = None
    agent_step_id: uuid.UUID | None = None
    visibility: Literal["customer", "staff"] = "customer"
    occurred_at: datetime


class PresenceUpdateRequest(BaseModel):
    presence: Literal["online", "offline"] = "online"


class TypingUpdateRequest(BaseModel):
    is_typing: bool


class RealtimeMutationResponse(BaseModel):
    ok: bool = True


class ReceiptMutationResponse(BaseModel):
    message_id: uuid.UUID
    delivered_at: datetime | None = None
    read_at: datetime | None = None


RealtimeEvent = (
    MessageCommittedEvent
    | PresenceChangedEvent
    | TypingEvent
    | ReceiptEvent
    | ConversationOwnerChangedEvent
    | ConversationStateChangedEvent
    | HandoffRequestedEvent
    | HandoffAcceptedEvent
    | HumanJoinedEvent
    | AIActivityEvent
)
