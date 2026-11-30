from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ImmutableORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True, use_enum_values=True)


class ConversationSummaryRead(ImmutableORMModel):
    id: UUID
    conversation_id: UUID
    ticket_id: UUID
    summary_version: int
    summary_text: str
    customer_request_summary: str
    support_response_summary: str
    open_questions: list[dict[str, Any]]
    confirmed_facts_json: list[dict[str, Any]]
    unverified_claims_json: list[dict[str, Any]]
    recommended_next_actions_json: list[dict[str, Any]]
    message_count: int
    last_message_id: UUID | None
    last_message_created_at: datetime | None
    generated_by: str
    generator_version: str
    is_current: bool
    expires_at: datetime | None
    invalidated_at: datetime | None
    invalidation_reason: str | None
    created_at: datetime


class ConversationSummaryHistoryRead(BaseModel):
    summaries: list[ConversationSummaryRead]


class CustomerSupportMemoryRead(ImmutableORMModel):
    id: UUID
    customer_id: UUID
    memory_type: str
    memory_key: str
    memory_value_json: dict[str, Any]
    confidence: float
    source_type: str
    source_id: UUID
    is_verified: bool
    valid_from: datetime
    expires_at: datetime | None
    invalidated_at: datetime | None
    invalidation_reason: str | None
    created_at: datetime


class MemoryEvidenceReferenceRead(ImmutableORMModel):
    id: UUID
    memory_id: UUID | None
    conversation_summary_id: UUID | None
    ticket_id: UUID | None
    conversation_id: UUID | None
    message_id: UUID | None
    agent_run_id: UUID | None
    approval_request_id: UUID | None
    evidence_type: str
    evidence_label: str | None
    created_at: datetime


class MemoryGenerationEventRead(ImmutableORMModel):
    id: UUID
    customer_id: UUID
    conversation_id: UUID | None
    ticket_id: UUID | None
    event_type: str
    generator: str
    generator_version: str
    input_message_count: int
    summaries_created: int
    memories_created: int
    memories_invalidated: int
    redactions_applied: int
    metadata_json: dict[str, Any]
    created_at: datetime


class RelatedTicketRead(BaseModel):
    ticket_id: UUID | str
    ticket_number: str
    subject: str
    category: str
    status: str
    priority: str
    created_at: str
    score: int = 0
    reasons: list[str] = Field(default_factory=list)


class UnresolvedTicketRead(BaseModel):
    ticket_id: UUID | str
    ticket_number: str
    subject: str
    category: str
    status: str
    priority: str
    created_at: str


class RecentResolutionRead(UnresolvedTicketRead):
    pass


class SupportContextRead(BaseModel):
    customer_id: UUID | str
    ticket_id: UUID | str | None = None
    current_ticket: dict[str, Any] | None = None
    current_summary: dict[str, Any] | None = None
    lifecycle_state: str | None = None
    assignment_state: dict[str, Any] | None = None
    approval_state: dict[str, Any] | None = None
    verified_order_context: list[dict[str, Any]] = Field(default_factory=list)
    related_tickets: list[dict[str, Any]] = Field(default_factory=list)
    unresolved_cases: list[dict[str, Any]] = Field(default_factory=list)
    recent_resolutions: list[dict[str, Any]] = Field(default_factory=list)
    memories: list[dict[str, Any]] = Field(default_factory=list)
    recurring_issue_indicators: list[dict[str, Any]] = Field(default_factory=list)
    evidence_references: list[dict[str, Any]] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    generated_at: str
    freshness: dict[str, Any] = Field(default_factory=dict)


class MemoryExtractionResultRead(BaseModel):
    memories_created: int
    memories_invalidated: int
    redactions_applied: int


class SummaryGenerationResultRead(BaseModel):
    summary: ConversationSummaryRead


class MemoryInvalidationRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=1000)


class SummaryInvalidationRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=1000)
