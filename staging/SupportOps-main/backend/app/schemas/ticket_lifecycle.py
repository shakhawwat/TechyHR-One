from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.ticket import TicketStatus
from app.schemas.common import ORMModel
from app.schemas.ticket import TicketRead


class TicketLifecycleRead(ORMModel):
    ticket_id: UUID
    status: TicketStatus
    feedback_state: str = "not_requested"
    resolved_at: datetime | None
    closed_at: datetime | None
    reopened_at: datetime | None
    resolution_code: str | None
    resolution_summary: str | None
    closure_reason: str | None
    last_status_changed_at: datetime | None


class TicketLifecycleEventRead(ORMModel):
    id: UUID
    ticket_id: UUID
    from_status: str
    to_status: str
    event_type: str
    actor_user_id: UUID | None
    source: str
    reason: str | None
    resolution_code: str | None
    closure_reason: str | None
    metadata_json: dict[str, object]
    created_at: datetime


class TicketTransitionRequest(BaseModel):
    to_status: TicketStatus
    reason: str | None = None


class TicketResolveRequest(BaseModel):
    resolution_code: str
    resolution_summary: str = Field(min_length=3, max_length=2000)


class TicketCloseRequest(BaseModel):
    closure_reason: str
    reason: str | None = None


class TicketReopenRequest(BaseModel):
    reason: str | None = None


class TicketWaitForCustomerRequest(BaseModel):
    reason: str | None = None


class TicketWaitForApprovalRequest(BaseModel):
    reason: str | None = None


class TicketTransitionResultRead(BaseModel):
    ticket: TicketRead
    event: TicketLifecycleEventRead | None
    changed: bool
    previous_status: TicketStatus
    current_status: TicketStatus
    transition_reason: str | None
