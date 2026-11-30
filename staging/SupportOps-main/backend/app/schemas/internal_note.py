from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.common import EntitySchema


class TicketInternalNoteCreate(BaseModel):
    body: str = Field(min_length=1, max_length=4000)


class TicketInternalNoteUpdate(BaseModel):
    body: str = Field(min_length=1, max_length=4000)


class TicketInternalNoteAuthorRead(BaseModel):
    id: UUID
    full_name: str
    role: str


class TicketInternalNoteRead(EntitySchema):
    ticket_id: UUID
    author_id: UUID
    author_name: str
    author_role: str
    body: str
    is_edited: bool
    edited_at: datetime | None


class TicketInternalNoteListResponse(BaseModel):
    notes: list[TicketInternalNoteRead]
    total: int
