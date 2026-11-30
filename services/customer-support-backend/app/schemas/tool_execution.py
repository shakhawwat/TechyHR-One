from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ToolRiskLevel(str, Enum):
    READ_ONLY = "read_only"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class ToolExecutionStatus(str, Enum):
    PLANNED = "planned"
    BLOCKED = "blocked"
    WAITING_APPROVAL = "waiting_approval"
    COMPLETED = "completed"
    FAILED = "failed"
    HANDOFF_REQUIRED = "handoff_required"


class ToolMutationType(str, Enum):
    NONE = "none"
    DRAFT = "draft"
    BUSINESS_STATE = "business_state"
    CUSTOMER_VISIBLE = "customer_visible"


class ToolExecutionErrorCode(str, Enum):
    VALIDATION_ERROR = "validation_error"
    NOT_FOUND = "not_found"
    PERMISSION_DENIED = "permission_denied"
    POLICY_BLOCKED = "policy_blocked"
    APPROVAL_REQUIRED = "approval_required"
    APPROVAL_REJECTED = "approval_rejected"
    STALE_EXECUTION = "stale_execution"
    IDEMPOTENCY_CONFLICT = "idempotency_conflict"
    TOOL_FAILURE = "tool_failure"
    TEMPORARY_FAILURE = "temporary_failure"
    HANDOFF_REQUIRED = "handoff_required"


class ToolDefinitionRead(BaseModel):
    name: str
    description: str
    category: str
    action_type: str
    risk_level: ToolRiskLevel
    mutation: ToolMutationType = ToolMutationType.NONE
    required_permission: str
    requires_customer: bool = False
    requires_order: bool = False
    requires_ticket: bool = False
    requires_conversation: bool = False
    supports_autonomous: bool = False
    supports_copilot_when_human_owned: bool = True
    safe_activity_label: str


class ToolExecutionContext(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tenant_id: UUID
    user_id: UUID | None = None
    conversation_id: UUID | None = None
    ticket_id: UUID | None = None
    customer_id: UUID | None = None
    agent_run_id: UUID | None = None
    queue_id: UUID | None = None
    support_channel_id: UUID | None = None
    autonomous: bool = True
    idempotency_key: str | None = Field(default=None, max_length=160)


class StrictToolInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EmptyToolInput(StrictToolInput):
    pass


class GetCustomerContextToolInput(StrictToolInput):
    customer_id: UUID | None = None


class GetOrderToolInput(StrictToolInput):
    order_id: UUID | None = None
    order_number: str | None = Field(default=None, min_length=1, max_length=100)

    @model_validator(mode="after")
    def require_lookup_key(self) -> "GetOrderToolInput":
        if self.order_id is None and not self.order_number:
            raise ValueError("Either order_id or order_number is required.")
        return self


class KnowledgeSearchToolInput(StrictToolInput):
    query: str = Field(min_length=2, max_length=500)
    intent: str = Field(default="general_support", max_length=100)
    limit: int = Field(default=3, ge=1, le=10)


class TicketContextToolInput(StrictToolInput):
    ticket_id: UUID | None = None


class ConversationSummaryToolInput(StrictToolInput):
    conversation_id: UUID | None = None


class EligibilityToolInput(StrictToolInput):
    order_id: UUID
    knowledge_query: str | None = Field(default=None, max_length=500)
    customer_message: str | None = Field(default=None, max_length=2_000)


class HandoffToolInput(StrictToolInput):
    reason: str = Field(min_length=2, max_length=120)
    target_queue_id: UUID | None = None


class ResponseDraftToolInput(StrictToolInput):
    draft_text: str = Field(min_length=1, max_length=20_000)


class ApprovalRequestToolInput(StrictToolInput):
    reason: str = Field(min_length=2, max_length=500)
    draft_content: str = Field(default="", max_length=20_000)
    action_type: str = Field(default="draft_review", max_length=100)


class ToolExecutionResult(BaseModel):
    tool: str
    status: ToolExecutionStatus
    executed: bool
    requires_approval: bool = False
    handoff_required: bool = False
    result: dict[str, Any] = Field(default_factory=dict)
    safe_summary: str
    error_code: ToolExecutionErrorCode | None = None
    agent_step_id: UUID | None = None
    approval_request_id: UUID | None = None
    execution_id: UUID | None = None


class SupportTaskPlanStep(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=80)
    tool_name: str = Field(min_length=1, max_length=100)
    status: ToolExecutionStatus = ToolExecutionStatus.PLANNED
    requires_approval: bool = False
    depends_on: list[str] = Field(default_factory=list)
    safe_label: str = Field(min_length=1, max_length=160)


class SupportTaskPlanStatus(str, Enum):
    CREATED = "created"
    RUNNING = "running"
    WAITING_APPROVAL = "waiting_approval"
    WAITING_HUMAN = "waiting_human"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class SupportTaskPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    goal: str = Field(min_length=1, max_length=300)
    action_type: str = Field(min_length=1, max_length=100)
    status: SupportTaskPlanStatus = SupportTaskPlanStatus.CREATED
    steps: list[SupportTaskPlanStep] = Field(default_factory=list)


class ActionExecutionRead(BaseModel):
    id: UUID
    tenant_id: UUID
    agent_run_id: UUID | None = None
    agent_step_id: UUID | None = None
    conversation_id: UUID | None = None
    ticket_id: UUID | None = None
    tool_name: str
    action_type: str
    status: str
    idempotency_key: str
    requires_approval: bool
    approval_request_id: UUID | None = None
    handoff_required: bool
    handoff_reason: str | None = None
    attempt_count: int
    last_error_code: str | None = None
    last_error_message_safe: str | None = None
    safe_summary: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class ActionExecutionDetailRead(ActionExecutionRead):
    result: dict[str, Any] = Field(default_factory=dict)
    approval_status: str | None = None


class ActionExecutionListRead(BaseModel):
    items: list[ActionExecutionRead]
    total: int
    page: int
    page_size: int


class AIActivityItemRead(BaseModel):
    event: str
    label: str
    conversation_id: UUID | None = None
    ticket_id: UUID | None = None
    execution_id: UUID | None = None
    status: str
    occurred_at: datetime


class AIActivityFeedRead(BaseModel):
    items: list[AIActivityItemRead]
    total: int
    limit: int


class AIOperationsPeriodRead(BaseModel):
    start_at: datetime
    end_at: datetime


class AIOperationsOverviewRead(BaseModel):
    ai_handling_now: int
    human_handling_now: int
    waiting_approval: int
    handoff_pending: int
    autonomous_resolutions: int | None = None
    human_handoffs: int
    policy_blocked: int
    execution_failures: int
    autonomous_resolution_rate: float | None = None
    handoff_rate: float
    sla_risks: int
    period: AIOperationsPeriodRead
