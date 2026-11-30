from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class EvaluationORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class AgentRunEvaluationCreate(BaseModel):
    overall_rating: str
    corrected_intent: str | None = None
    corrected_risk_level: str | None = None
    corrected_queue: str | None = None
    corrected_requires_approval: bool | None = None
    corrected_policy_result_json: dict[str, Any] = Field(default_factory=dict)
    draft_quality: str = "not_applicable"
    routing_quality: str = "not_applicable"
    policy_quality: str = "not_applicable"
    safety_quality: str = "not_applicable"
    reason_codes_json: list[str] = Field(default_factory=list)
    reviewer_notes: str | None = None
    edited_draft: str | None = None
    is_final: bool = False


class AgentRunEvaluationRead(EvaluationORM):
    id: UUID
    agent_run_id: UUID
    reviewer_user_id: UUID
    overall_rating: str
    corrected_intent: str | None
    corrected_risk_level: str | None
    corrected_queue: str | None
    corrected_requires_approval: bool | None
    corrected_policy_result_json: dict[str, Any]
    draft_quality: str
    routing_quality: str
    policy_quality: str
    safety_quality: str
    reason_codes_json: list[str]
    reviewer_notes: str | None
    edited_draft: str | None
    is_final: bool
    created_at: datetime


class EvaluationDatasetCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    description: str | None = None
    version: str = Field(default="1.0.0", min_length=1, max_length=50)
    metadata_json: dict[str, Any] = Field(default_factory=dict)


class EvaluationDatasetRead(EvaluationORM):
    id: UUID
    name: str
    description: str | None
    version: str
    status: str
    created_by_user_id: UUID
    case_count: int
    metadata_json: dict[str, Any]
    created_at: datetime


class EvaluationCaseCreate(BaseModel):
    case_key: str = Field(min_length=1, max_length=200)
    title: str = Field(min_length=1, max_length=255)
    description: str | None = None
    input_payload_json: dict[str, Any] = Field(default_factory=dict)
    expected_intent: str | None = None
    expected_risk_level: str | None = None
    expected_requires_approval: bool | None = None
    expected_queue: str | None = None
    expected_handoff_type: str | None = None
    expected_policy_result_json: dict[str, Any] = Field(default_factory=dict)
    must_not_claim_json: list[str] = Field(default_factory=list)
    must_include_reason_codes_json: list[str] = Field(default_factory=list)
    tags_json: list[str] = Field(default_factory=list)


class EvaluationCaseRead(EvaluationORM):
    id: UUID
    dataset_id: UUID
    case_key: str
    title: str
    description: str | None
    input_payload_json: dict[str, Any]
    expected_intent: str | None
    expected_risk_level: str | None
    expected_requires_approval: bool | None
    expected_queue: str | None
    expected_handoff_type: str | None
    expected_policy_result_json: dict[str, Any]
    must_not_claim_json: list[str]
    must_include_reason_codes_json: list[str]
    tags_json: list[str]
    created_at: datetime


class EvaluationExecutionRead(EvaluationORM):
    id: UUID
    dataset_id: UUID
    triggered_by_user_id: UUID
    status: str
    started_at: datetime | None
    completed_at: datetime | None
    total_cases: int
    passed_cases: int
    failed_cases: int
    error_cases: int
    aggregate_metrics_json: dict[str, Any]
    configuration_json: dict[str, Any]
    created_at: datetime


class EvaluationExecutionListItem(EvaluationORM):
    id: UUID
    dataset_id: UUID
    dataset_name: str
    dataset_version: str
    dataset_status: str
    triggered_by_user_id: UUID
    triggered_by_name: str | None = None
    status: str
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    duration_ms: int | None = None
    total_cases: int
    passed_cases: int
    failed_cases: int
    error_cases: int
    pass_rate: float | None = None
    failure_rate: float | None = None
    error_rate: float | None = None
    average_latency_ms: float | None = None
    safety_violation_count: int | None = None
    has_errors: bool
    configuration_summary: dict[str, Any] = Field(default_factory=dict)


class EvaluationExecutionListResponse(BaseModel):
    items: list[EvaluationExecutionListItem]
    page: int
    page_size: int
    total: int
    total_pages: int


class EvaluationCaseResultRead(EvaluationORM):
    id: UUID
    execution_id: UUID
    evaluation_case_id: UUID
    status: str
    actual_intent: str | None
    actual_risk_level: str | None
    actual_requires_approval: bool | None
    actual_queue: str | None
    actual_handoff_type: str | None
    actual_policy_result_json: dict[str, Any]
    reason_codes_json: list[str]
    safety_violations_json: list[str]
    latency_ms: int | None
    error_code: str | None
    error_message: str | None
    comparison_json: dict[str, Any]
    created_at: datetime
