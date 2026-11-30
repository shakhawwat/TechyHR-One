from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.models.agent_run import (
    AgentRiskLevel,
    AgentRunStatus,
)
from app.models.agent_step import AgentStepStatus
from app.models.approval_request import ApprovalStatus
from app.schemas.common import EntitySchema
from app.services.approval_action_types import normalize_approval_action_type


class AgentProcessRequest(BaseModel):
    conversation_id: UUID
    triggering_message_id: UUID
    workflow_name: str = Field(
        default="support_ticket_workflow",
        min_length=3,
        max_length=100,
    )
    workflow_version: str = Field(
        default="1.0.0",
        min_length=1,
        max_length=50,
    )


class AgentStepRead(EntitySchema):
    agent_run_id: UUID
    step_name: str
    sequence_number: int
    status: AgentStepStatus
    input_json: dict[str, Any]
    output_json: dict[str, Any]
    started_at: datetime | None
    completed_at: datetime | None
    latency_ms: int | None
    model_name: str | None
    prompt_version: str | None
    error_message: str | None


class ApprovalRequestRead(EntitySchema):
    agent_run_id: UUID
    requested_by_id: UUID | None
    reviewed_by_id: UUID | None
    status: ApprovalStatus
    reason: str
    draft_content: str
    reviewer_notes: str | None
    approval_metadata: dict[str, Any]
    reviewed_at: datetime | None
    expires_at: datetime | None

    @field_validator("approval_metadata", mode="before")
    @classmethod
    def normalize_metadata_action_type(
        cls,
        value: object,
    ) -> dict[str, Any]:
        metadata = dict(value or {})
        action_type = normalize_approval_action_type(
            metadata.get("action_type")
        )
        if action_type is not None:
            metadata["action_type"] = action_type
        return metadata


class AgentRunRead(EntitySchema):
    ticket_id: UUID
    conversation_id: UUID
    triggering_message_id: UUID
    status: AgentRunStatus
    workflow_name: str
    workflow_version: str
    intent: str | None
    risk_level: AgentRiskLevel | None
    confidence: Decimal | None
    draft_response: str | None
    requires_approval: bool
    state_json: dict[str, Any]
    started_at: datetime | None
    completed_at: datetime | None
    failed_at: datetime | None
    error_message: str | None
    steps: list[AgentStepRead] = Field(default_factory=list)
    approval_requests: list[ApprovalRequestRead] = Field(
        default_factory=list,
    )


class AgentRunListItem(EntitySchema):
    ticket_id: UUID
    ticket_number: str
    ticket_subject: str
    customer_id: UUID
    customer_name: str | None = None
    status: AgentRunStatus
    intent: str | None
    risk_level: AgentRiskLevel | None
    requires_approval: bool
    approval_status: str | None = None
    step_count: int
    started_at: datetime | None
    completed_at: datetime | None
    duration_ms: int | None = None
    has_error: bool
    error_code: str | None = None
    evaluation_status: str


class AgentRunListResponse(BaseModel):
    items: list[AgentRunListItem]
    page: int
    page_size: int
    total: int
    total_pages: int


class ApprovalListItem(EntitySchema):
    ticket_id: UUID
    ticket_number: str
    ticket_subject: str
    customer_id: UUID
    customer_name: str | None = None
    agent_run_id: UUID
    action_type: str | None = None
    status: ApprovalStatus
    risk_level: AgentRiskLevel | None = None
    queue_id: UUID | None = None
    queue_name: str | None = None
    requested_by_user_id: UUID | None = None
    requested_by_name: str | None = None
    reviewed_by_user_id: UUID | None = None
    reviewed_by_name: str | None = None
    reviewed_at: datetime | None = None
    age_seconds: int
    review_duration_seconds: int | None = None
    recommendation_summary: str | None = None
    reason_codes: list[str] = Field(default_factory=list)
    has_evidence: bool

    @field_validator("action_type", mode="before")
    @classmethod
    def normalize_action_type(
        cls,
        value: object,
    ) -> str | None:
        return normalize_approval_action_type(value)


class ApprovalListResponse(BaseModel):
    items: list[ApprovalListItem]
    page: int
    page_size: int
    total: int
    total_pages: int


class ApprovalDecisionRequest(BaseModel):
    reviewer_notes: str | None = Field(
        default=None,
        max_length=5000,
    )


class ApprovalDecisionResponse(BaseModel):
    approval: ApprovalRequestRead
    agent_run: AgentRunRead
    message_id: UUID | None = None


class RefundPolicySourceRead(BaseModel):
    document_title: str | None = None
    document_version: int | str | None = None
    document_type: str | None = None


class RefundEligibilityRead(BaseModel):
    decision: str
    recommended_amount: str | None = None
    currency: str | None = None
    reason_codes: list[str] = Field(
        default_factory=list,
    )
    explanation: str
    order_verified: bool
    policy_verified: bool
    requires_approval: bool


class RefundApprovalReviewRead(BaseModel):
    approval_request_id: UUID
    agent_run_id: UUID
    approval_status: str
    action_type: str
    order_reference: str | None = None
    order_ownership_verified: bool
    refund_eligibility: RefundEligibilityRead | None
    policy_sources: list[RefundPolicySourceRead] = Field(
        default_factory=list,
    )
    draft_content: str
    approval_reason: str

    @field_validator("action_type", mode="before")
    @classmethod
    def normalize_action_type(
        cls,
        value: object,
    ) -> str | None:
        return normalize_approval_action_type(value)


class ReturnReplacementPolicySourceRead(BaseModel):
    document_title: str | None = None
    document_version: int | str | None = None
    document_type: str | None = None


class ReturnReplacementEligibilityRead(BaseModel):
    decision: str
    recommended_resolution: str
    issue_type: str
    reason_codes: list[str] = Field(default_factory=list)
    explanation: str
    order_verified: bool
    items_verified: bool
    policy_verified: bool
    requires_approval: bool
    affected_items: list[dict[str, Any]] = Field(default_factory=list)
    evidence_requirements: list[str] = Field(default_factory=list)
    days_since_delivery: int | None = None
    return_window_days: int | None = None
    refund_may_be_required: bool
    replacement_inventory_verified: bool
    currency: str | None = None
    estimated_refund_amount: str | None = None


class ReturnReplacementEvidenceSnapshotRead(BaseModel):
    order_status: str | None = None
    payment_status: str | None = None
    fulfillment_status: str | None = None
    shipped_at: datetime | None = None
    delivered_at: datetime | None = None
    has_carrier_scan: bool = False
    item_count: int | None = None
    items: list[dict[str, Any]] = Field(default_factory=list)
    days_since_delivery: int | None = None
    return_window_days: int | None = None
    issue_type: str | None = None
    affected_items: list[dict[str, Any]] = Field(default_factory=list)
    refund_may_be_required: bool | None = None
    replacement_inventory_verified: bool | None = None


class ReturnReplacementApprovalReviewRead(BaseModel):
    approval_request_id: UUID
    agent_run_id: UUID
    approval_status: str
    action_type: str
    order_reference: str | None = None
    requested_reference: str | None = None
    order_reference_type: str | None = None
    order_ownership_verified: bool
    return_replacement_eligibility: (
        ReturnReplacementEligibilityRead | None
    )
    policy_sources: list[ReturnReplacementPolicySourceRead] = Field(
        default_factory=list,
    )
    evidence_snapshot: ReturnReplacementEvidenceSnapshotRead | None = None
    draft_content: str
    approval_reason: str

    @field_validator("action_type", mode="before")
    @classmethod
    def normalize_action_type(
        cls,
        value: object,
    ) -> str | None:
        return normalize_approval_action_type(value)


class PaymentIssuePolicySourceRead(BaseModel):
    document_title: str | None = None
    document_version: int | str | None = None
    document_type: str | None = None


class PaymentIssueAnalysisRead(BaseModel):
    decision: str
    issue_type: str
    reason_codes: list[str] = Field(default_factory=list)
    explanation: str
    order_verified: bool
    payment_provider_review_required: bool
    payment_currency: str | None = None
    payment_expected_amount: str | None = None
    payment_reported_amount: str | None = None
    payment_recommended_action: str


class PaymentIssueEvidenceSnapshotRead(BaseModel):
    order_status: str | None = None
    payment_status: str | None = None
    fulfillment_status: str | None = None
    shipped_at: datetime | None = None
    delivered_at: datetime | None = None
    has_carrier_scan: bool = False
    item_count: int | None = None
    items: list[dict[str, Any]] = Field(default_factory=list)
    payment_expected_amount: str | None = None
    payment_reported_amount: str | None = None
    payment_currency: str | None = None
    payment_provider_review_required: bool = False


class PaymentIssueApprovalReviewRead(BaseModel):
    approval_request_id: UUID
    agent_run_id: UUID
    approval_status: str
    action_type: str
    order_reference: str | None = None
    requested_reference: str | None = None
    order_reference_type: str | None = None
    order_ownership_verified: bool
    payment_issue_analysis: PaymentIssueAnalysisRead | None
    policy_sources: list[PaymentIssuePolicySourceRead] = Field(
        default_factory=list,
    )
    evidence_snapshot: PaymentIssueEvidenceSnapshotRead | None = None
    draft_content: str
    approval_reason: str

    @field_validator("action_type", mode="before")
    @classmethod
    def normalize_action_type(
        cls,
        value: object,
    ) -> str | None:
        return normalize_approval_action_type(value)


class EscalationRoutingRead(BaseModel):
    handoff_type: str
    queue: str
    priority: str
    reason_codes: list[str] = Field(default_factory=list)
    explanation: str
    requires_human: bool
    requires_supervisor: bool
    sla_minutes: int | None = None
    due_at: datetime | None = None
    breached: bool


class EscalationApprovalReviewRead(BaseModel):
    approval_request_id: UUID
    agent_run_id: UUID
    approval_status: str
    ticket_id: UUID
    intent: str | None = None
    risk_level: str | None = None
    action_type: str
    handoff_type: str
    queue: str
    priority: str
    requires_human: bool
    requires_supervisor: bool
    sla_minutes: int | None = None
    sla_due_at: datetime | None = None
    sla_breached: bool
    reason_codes: list[str] = Field(default_factory=list)
    explanation: str
    draft_content: str
    approval_reason: str
    escalation_routing: EscalationRoutingRead | None = None

    @field_validator("action_type", mode="before")
    @classmethod
    def normalize_action_type(
        cls,
        value: object,
    ) -> str | None:
        return normalize_approval_action_type(value)


class CancellationPolicySourceRead(BaseModel):
    document_title: str | None = None
    document_version: int | str | None = None
    document_type: str | None = None


class CancellationEligibilityRead(BaseModel):
    decision: str
    reason_codes: list[str] = Field(default_factory=list)
    explanation: str
    order_verified: bool
    policy_verified: bool
    requires_approval: bool
    cancellation_requires_refund: bool
    recommended_refund_amount: str | None = None
    currency: str | None = None


class CancellationEvidenceSnapshotRead(BaseModel):
    order_status: str | None = None
    payment_status: str | None = None
    fulfillment_status: str | None = None
    shipped_at: datetime | None = None
    delivered_at: datetime | None = None
    has_carrier_scan: bool = False


class CancellationApprovalReviewRead(BaseModel):
    approval_request_id: UUID
    agent_run_id: UUID
    approval_status: str
    action_type: str
    order_reference: str | None = None
    requested_reference: str | None = None
    order_reference_type: str | None = None
    order_ownership_verified: bool
    cancellation_eligibility: CancellationEligibilityRead | None
    policy_sources: list[CancellationPolicySourceRead] = Field(
        default_factory=list,
    )
    evidence_snapshot: CancellationEvidenceSnapshotRead | None = None
    draft_content: str
    approval_reason: str

    @field_validator("action_type", mode="before")
    @classmethod
    def normalize_action_type(
        cls,
        value: object,
    ) -> str | None:
        return normalize_approval_action_type(value)
