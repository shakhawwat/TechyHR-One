from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, model_validator


from app.schemas.message import MessageAttachmentRead, MessageAttachmentCreate
from app.schemas.conversation import ConversationHandoffRead, ConversationOwnerRead

class CustomerPortalClaimExchangeRequest(BaseModel):
    token: str = Field(min_length=20, max_length=512)


class CustomerPortalClaimExchangeResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    ticket_id: UUID
    redirect_url: str


class CustomerMessageRead(BaseModel):
    message_id: UUID
    sender_type: str
    sender_user_id: str | None = None
    sender_name: str | None = None
    content: str
    created_at: datetime
    delivered_at: datetime | None = None
    read_at: datetime | None = None
    attachments: list[MessageAttachmentRead] = Field(default_factory=list)


class CustomerTicketListItem(BaseModel):
    ticket_id: UUID
    ticket_number: str
    subject: str
    safe_status_code: str
    safe_status_label: str
    created_at: datetime
    updated_at: datetime
    customer_facing_summary: str | None = None
    last_message_preview: str | None = None
    last_message_at: datetime | None = None


class CustomerTicketListResponse(BaseModel):
    items: list[CustomerTicketListItem]
    page: int
    page_size: int
    total: int
    total_pages: int


class CustomerTicketDetail(BaseModel):
    ticket_id: UUID
    ticket_number: str
    subject: str
    customer_facing_summary: str | None = None
    safe_category_label: str
    safe_status_code: str
    safe_status_label: str
    created_at: datetime
    updated_at: datetime
    conversation_id: UUID
    can_reply: bool
    reply_block_reason: str | None = None
    handoff_started_at: datetime | None = None
    assigned_to_id: UUID | None = None
    assigned_agent_name: str | None = None
    conversation_owner: ConversationOwnerRead | None = None
    conversation_runtime_state: str | None = None
    handoff: ConversationHandoffRead | None = None
    ai_assistance_available: bool = False
    feedback_state: str = "not_requested"
    resolution_confirmation_required: bool = False
    feedback_requested: bool = False
    has_feedback: bool = False

class CustomerConversationRead(BaseModel):
    conversation_id: UUID
    messages: list[CustomerMessageRead]


class CustomerFollowUpCreate(BaseModel):
    content: str = Field(max_length=20_000)
    idempotency_key: str = Field(min_length=8, max_length=200)
    attachments: list[MessageAttachmentCreate] = Field(default_factory=list)

    @model_validator(mode='after')
    def check_content_or_attachments(self) -> 'CustomerFollowUpCreate':
        if not self.content.strip() and not self.attachments:
            raise ValueError("Message must have either content or attachments.")
        return self


class CustomerFollowUpResult(BaseModel):
    ticket_id: UUID
    conversation_id: UUID
    message: CustomerMessageRead
    safe_status_code: str
    safe_status_label: str
    can_reply: bool
    reply_block_reason: str | None = None


class CustomerFeedbackCreate(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str | None = Field(None, max_length=5000)


class CustomerResolutionConfirmationCreate(BaseModel):
    resolved: bool


class CustomerResolutionConfirmationRead(BaseModel):
    ticket_id: UUID
    safe_status_code: str
    safe_status_label: str
    feedback_state: str
    message: str
    can_reply: bool
    reply_block_reason: str | None = None


class CustomerFeedbackDeclineRead(BaseModel):
    ticket_id: UUID
    safe_status_code: str
    safe_status_label: str
    feedback_state: str
    message: str


class CustomerFeedbackRead(BaseModel):
    id: UUID
    ticket_id: UUID
    rating: int
    comment: str | None
    created_at: datetime
