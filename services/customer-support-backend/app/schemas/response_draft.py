import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.ticket import TicketStatus
from app.models.ticket_response_draft import TicketResponseDraftStatus
from app.schemas.message import MessageAttachmentCreate


class TicketResponseDraftRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    ticket_id: uuid.UUID
    author_user_id: uuid.UUID
    source_agent_run_id: uuid.UUID | None
    approval_request_id: uuid.UUID | None
    sent_message_id: uuid.UUID | None
    original_ai_text: str
    current_text: str
    status: TicketResponseDraftStatus
    version: int
    created_at: datetime
    updated_at: datetime
    sent_at: datetime | None


class TicketResponseDraftListResponse(BaseModel):
    items: list[TicketResponseDraftRead]


class TicketResponseDraftCreate(BaseModel):
    source_agent_run_id: uuid.UUID | None = None
    approval_request_id: uuid.UUID | None = None
    current_text: str = Field(..., min_length=1)


class TicketResponseDraftUpdate(BaseModel):
    current_text: str = Field(..., min_length=1)
    expected_version: int


class TicketResponseValidationRequest(BaseModel):
    pass


class TicketResponseValidationResult(BaseModel):
    status: str
    allowed: bool
    reason_codes: list[str]
    warnings: list[str]
    sanitized_text: str | None = None


class TicketResponseSendRequest(BaseModel):
    expected_version: int
    next_status: TicketStatus | None = None
    attachments: list[MessageAttachmentCreate] = Field(default_factory=list)


class TicketResponseSendResult(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    draft: TicketResponseDraftRead
    message_id: uuid.UUID
    ticket_status: TicketStatus
