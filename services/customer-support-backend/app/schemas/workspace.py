"""Workspace schemas.

Defines the composed response for GET /tickets/{ticket_id}/workspace.
Each section is optional to allow graceful degradation when a source is
unavailable.  Only the ticket section is always present.
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.assignment import TicketAssignmentEventRead, TicketAssignmentRead
from app.schemas.conversation import (
    AIActivityRead,
    ConversationHandoffRead,
    ConversationOwnerRead,
)
from app.schemas.internal_note import TicketInternalNoteRead
from app.schemas.order import OrderRead
from app.schemas.response_draft import TicketResponseDraftRead, TicketResponseValidationResult
from app.schemas.ticket import TicketRead
from app.schemas.ticket_lifecycle import TicketLifecycleRead


# ---------------------------------------------------------------------------
# Sub-schemas
# ---------------------------------------------------------------------------


class WorkspaceCustomerRead(BaseModel):
    """Augmented customer section with user display fields."""

    id: UUID
    user_id: UUID
    email: str
    full_name: str
    external_customer_id: str | None
    phone: str | None
    risk_flag: bool


class WorkspaceConversationRead(BaseModel):
    id: UUID
    ticket_id: UUID
    status: str
    channel: str
    created_at: datetime
    owner: ConversationOwnerRead | None = None
    runtime_state: str | None = None
    ai_assistance_available: bool = False
    handoff: ConversationHandoffRead | None = None
    ai_activity: list[AIActivityRead] = Field(default_factory=list)
    message_count: int
    messages: list[dict[str, Any]] = Field(default_factory=list)
    """Last 50 messages (newest first) as lightweight dicts."""


class HandoffContextRead(BaseModel):
    pending: bool = False
    reason: str | None = None
    target_queue_id: UUID | None = None
    requested_at: datetime | None = None
    accepted_at: datetime | None = None
    completed: list[str] = Field(default_factory=list)
    human_action_needed: str | None = None


class AIContextRead(BaseModel):
    intent: str | None = None
    intent_confidence: Decimal | None = None
    risk: str | None = None
    reason_codes: list[str] = Field(default_factory=list)
    queue_recommendation: str | None = None
    handoff_type: str | None = None
    sla_recommendation: str | None = None
    draft_response: str | None = None
    agent_run_id: UUID | None = None
    agent_run_status: str | None = None
    suggestions: list["AISuggestionRead"] = Field(default_factory=list)


class AISuggestionRead(BaseModel):
    id: str
    rank: int
    label: str
    customer_reply: str
    recommended_action: str
    evidence: str
    confidence: Decimal
    requires_approval: bool = False
    recommended: bool = False
    provider: str = "deterministic"
    fallback_reason: str | None = None
    attachment_notice: str | None = None


class SLASummaryRead(BaseModel):
    sla_minutes: int | None = None
    due_at: datetime | None = None
    is_breached: bool = False
    is_warning: bool = False
    priority: str | None = None


class WorkspaceNotificationSummaryRead(BaseModel):
    unread_count: int = 0
    latest_notifications: list[dict[str, Any]] = Field(default_factory=list)


class AllowedActionsRead(BaseModel):
    # Assignment
    can_assign: bool = False
    can_reassign: bool = False
    can_unassign: bool = False
    # Notes
    can_add_internal_note: bool = False
    can_edit_own_note: bool = False
    # Approval
    can_approve: bool = False
    can_reject: bool = False
    # Lifecycle
    can_triage: bool = False
    can_start_work: bool = False
    can_wait_for_customer: bool = False
    can_wait_for_approval: bool = False
    can_resolve: bool = False
    can_close: bool = False
    can_reopen: bool = False
    # Response (not in this slice)
    can_send_response: bool = False
    can_interact_with_customer: bool = False
    send_block_reason: str = "Response sending is not implemented in this slice."


class WorkspaceLinksRead(BaseModel):
    ticket_detail: str
    approval_detail: str | None = None
    agent_run_trace: str | None = None
    conversation: str | None = None
    ticket_timeline: str | None = None


class WorkspaceResponseWorkflowRead(BaseModel):
    ai_suggestion: str | None = None
    ai_suggestions: list[AISuggestionRead] = Field(default_factory=list)
    active_draft: TicketResponseDraftRead | None = None
    validation: TicketResponseValidationResult | None = None
    can_create_draft: bool = False
    can_edit_draft: bool = False
    can_validate: bool = False
    can_send: bool = False
    send_block_reason: str | None = None


# ---------------------------------------------------------------------------
# Top-level workspace response
# ---------------------------------------------------------------------------


class WorkspaceRead(BaseModel):
    ticket: TicketRead
    customer: WorkspaceCustomerRead | None = None
    order: OrderRead | None = None
    conversation: WorkspaceConversationRead | None = None
    internal_notes: list[TicketInternalNoteRead] = Field(default_factory=list)
    assignment: TicketAssignmentRead | None = None
    assignment_history: list[TicketAssignmentEventRead] = Field(default_factory=list)
    lifecycle: TicketLifecycleRead | None = None
    approval: dict[str, Any] | None = None
    """Lightweight approval summary; full detail via approval_detail link."""
    latest_agent_run: dict[str, Any] | None = None
    ai_context: AIContextRead = Field(default_factory=AIContextRead)
    handoff_context: HandoffContextRead | None = None
    memory_context: dict[str, Any] | None = None
    sla: SLASummaryRead = Field(default_factory=SLASummaryRead)
    notifications: WorkspaceNotificationSummaryRead = Field(
        default_factory=WorkspaceNotificationSummaryRead
    )
    allowed_actions: AllowedActionsRead = Field(default_factory=AllowedActionsRead)
    response_workflow: WorkspaceResponseWorkflowRead | None = None
    links: WorkspaceLinksRead
