from typing import Any
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.models.message import MessageSenderType, MessageVisibility
from app.schemas.common import EntitySchema


class MessageAttachmentCreate(BaseModel):
    storage_key: str
    file_name: str
    content_type: str
    file_size_bytes: int

class MessageCreate(BaseModel):
    conversation_id: UUID
    sender_id: UUID | None = None
    sender_type: MessageSenderType
    visibility: MessageVisibility = MessageVisibility.STAFF_ONLY
    content: str = Field(max_length=20_000)
    redacted_content: str | None = None
    model_generated: bool = False
    message_metadata: dict[str, Any] = Field(default_factory=dict)
    attachments: list[MessageAttachmentCreate] = Field(default_factory=list)

    @model_validator(mode='after')
    def check_content_or_attachments(self) -> 'MessageCreate':
        if not self.content.strip() and not self.attachments:
            raise ValueError("Message must have either content or attachments.")
        return self


class MessageAttachmentRead(EntitySchema):
    message_id: UUID
    uploader_user_id: UUID | None
    storage_key: str
    file_name: str
    content_type: str
    file_size_bytes: int


class MessageRead(EntitySchema):
    conversation_id: UUID
    sender_id: UUID | None
    sender_type: MessageSenderType
    visibility: MessageVisibility
    content: str
    redacted_content: str | None
    model_generated: bool
    delivered_at: datetime | None = None
    read_at: datetime | None = None
    message_metadata: dict[str, Any]
    attachments: list[MessageAttachmentRead] = Field(default_factory=list)
