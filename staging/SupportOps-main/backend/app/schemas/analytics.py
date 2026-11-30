import uuid
from typing import Any

from pydantic import BaseModel, Field


class AnalyticsOverviewRead(BaseModel):
    total_tickets: int
    open_tickets: int
    resolved_tickets: int
    closed_tickets: int
    reopened_tickets: int
    ai_processed_tickets: int
    successful_agent_runs: int
    failed_agent_runs: int
    human_handoff_count: int
    human_handoff_rate: float
    approval_required_count: int
    approval_rate: float
    approval_approved_count: int
    approval_rejected_count: int
    average_agent_run_latency_ms: float | None
    average_resolution_time_seconds: float | None
    sla_warning_count: int
    sla_breach_count: int
    sla_breach_rate: float
    active_assignments: int
    unassigned_open_tickets: int
    notification_failure_count: int


class TicketMetricsRead(BaseModel):
    by_status: dict[str, int]
    by_category: dict[str, int]
    by_priority: dict[str, int]
    creation_trend: list[dict[str, Any]] = Field(default_factory=list)
    resolution_trend: list[dict[str, Any]] = Field(default_factory=list)
    reopen_rate: float
    average_resolution_time_seconds: float | None
    unresolved_age_buckets: dict[str, int]
    repeat_contact_indicators: int
    related_ticket_count: int
    waiting_for_approval: int
    waiting_for_customer: int


class AgentRunMetricsRead(BaseModel):
    total_runs: int
    completed_runs: int
    failed_runs: int
    waiting_for_approval_runs: int
    success_rate: float
    failure_rate: float
    runs_by_intent: dict[str, int]
    runs_by_risk_level: dict[str, int]
    average_latency_ms: float | None
    p50_latency_ms: int | None
    p95_latency_ms: int | None
    average_steps_per_run: float
    workflow_fallback_count: int
    retry_count: int
    approval_requirement_rate: float
    handoff_rate: float


class ApprovalMetricsRead(BaseModel):
    created: int
    pending: int
    approved: int
    rejected: int
    approval_rate: float
    rejection_rate: float
    average_review_time_seconds: float | None
    oldest_pending_approval_age_seconds: float | None
    approvals_by_action_type: dict[str, int]
    approvals_by_queue: dict[str, int]
    approvals_by_risk_level: dict[str, int]
    re_review_conflict_count: int = 0


class SLAMetricsRead(BaseModel):
    cases_with_sla: int
    warnings: int
    breaches: int
    breach_rate: float
    average_time_remaining_at_warning: float | None = None
    average_time_overdue: float | None = None
    breaches_by_queue: dict[str, int]
    breaches_by_priority: dict[str, int]
    active_at_risk_tickets: int
    oldest_breached_ticket_age_seconds: float | None = None


class QueueMetricRead(BaseModel):
    queue_id: uuid.UUID
    queue_name: str
    active_assignments: int
    unassigned_waiting: int
    eligible_agents: int
    available_agents: int
    busy_agents: int
    capacity_total: int
    capacity_used: int
    capacity_remaining: int
    average_ticket_age: float | None = None
    sla_breach_count: int | None = None
    approval_backlog: int | None = None


class QueueMetricsRead(BaseModel):
    queues: list[QueueMetricRead]


class AgentMetricRead(BaseModel):
    agent_profile_id: uuid.UUID
    user_id: uuid.UUID
    active_assignments: int
    resolved_ticket_count: int | None = None
    average_resolution_time: float | None = None
    approval_actions: int | None = None
    current_capacity: int
    remaining_capacity: int
    availability_status: str
    oldest_assignment_age: int | None = None


class AgentMetricsRead(BaseModel):
    agents: list[AgentMetricRead]


class SafetyMetricsRead(BaseModel):
    unsafe_draft_validation_failures: int
    unsupported_execution_claim_detections: int
    prohibited_memory_attempts: int
    customer_authorization_failures: int
    approval_bypass_attempts: int
    invalid_lifecycle_transition_attempts: int
    failed_assignment_attempts: int
    duplicate_webhook_count: int
    sensitive_data_redaction_count: int
    workflow_errors_by_code: dict[str, int]


class MemoryMetricsRead(BaseModel):
    summaries_generated: int
    summaries_refreshed: int
    summaries_invalidated: int
    active_memories: int
    expired_memories: int
    invalidated_memories: int
    redactions_applied: int
    prohibited_memories_rejected: int
    recurring_issue_memories: int
    average_summary_message_count: float | None
    memory_context_build_count: int
