from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.ticket import (
    TicketCategory,
    TicketPriority,
    TicketStatus,
)
from app.schemas.common import EntitySchema
from app.services.ticket_sla import TicketSLAState


class TicketCreate(BaseModel):
    customer_id: UUID
    subject: str = Field(
        min_length=3,
        max_length=255,
    )
    description: str | None = Field(default=None, max_length=20_000)
    category: TicketCategory = TicketCategory.GENERAL
    priority: TicketPriority = TicketPriority.NORMAL
    order_id: UUID | None = None
    subcategory: str | None = Field(default=None, max_length=100)
    required_support_role: str | None = Field(default=None, max_length=100)
    created_by_source: str = Field(default="manual", max_length=50)


class TicketUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    assigned_to_id: UUID | None = None
    subject: str | None = Field(
        default=None,
        min_length=3,
        max_length=255,
    )
    summary: str | None = None
    priority: TicketPriority | None = None
    category: TicketCategory | None = None
    customer_facing_summary: str | None = None
    internal_ai_summary: str | None = None
    subcategory: str | None = Field(default=None, max_length=100)
    required_support_role: str | None = Field(default=None, max_length=100)


class TicketRead(EntitySchema):
    customer_id: UUID
    assigned_to_id: UUID | None
    order_id: UUID | None = None
    ticket_number: str
    subject: str
    description: str | None = None
    summary: str | None
    customer_facing_summary: str | None = None
    internal_ai_summary: str | None = None
    summary_generated_at: datetime | None = None
    summary_current: bool | None = None
    summary_stale_reason: str | None = None
    subcategory: str | None = None
    required_support_role: str | None = None
    assignment_method: str | None = None
    sla_due_at: datetime | None = None
    assigned_at: datetime | None = None
    first_response_at: datetime | None = None
    feedback_state: str = "not_requested"
    customer_feedback_rating: int | None = None
    customer_feedback_comment: str | None = None
    customer_feedback_submitted_at: datetime | None = None
    created_by_source: str = "manual"
    status: TicketStatus
    priority: TicketPriority
    category: TicketCategory
    resolved_at: datetime | None
    closed_at: datetime | None
    reopened_at: datetime | None = None
    resolution_code: str | None = None
    resolution_summary: str | None = None
    closure_reason: str | None = None
    last_status_changed_at: datetime | None = None


class TicketListItem(EntitySchema):
    customer_id: UUID
    customer_name: str | None = None
    customer_email: str | None = None
    ticket_number: str
    subject: str
    status: TicketStatus
    priority: TicketPriority
    category: TicketCategory
    assigned_agent_id: UUID | None = None
    assigned_agent_name: str | None = None
    queue_id: UUID | None = None
    queue_name: str | None = None
    requires_approval: bool = False
    approval_status: str | None = None
    sla_state: TicketSLAState | None = None
    age_seconds: int
    last_activity_at: datetime | None = None
    last_message_at: datetime | None = None
    last_customer_message_at: datetime | None = None
    last_message_preview: str | None = None
    needs_agent_response: bool = False


class TicketListResponse(BaseModel):
    items: list[TicketListItem]
    page: int
    page_size: int
    total: int
    total_pages: int


class TicketAttachmentRead(EntitySchema):
    ticket_id: UUID
    message_id: UUID | None = None
    source_message_attachment_id: UUID | None = None
    uploaded_by_user_id: UUID | None = None
    storage_key: str
    file_name: str
    content_type: str
    file_size_bytes: int
    visibility: str


class TicketSummaryRefreshRead(BaseModel):
    ticket_id: UUID
    customer_facing_summary: str | None = None
    internal_ai_summary: str | None = None
    summary_generated_at: datetime | None = None
    summary_current: bool
