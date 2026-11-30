from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.workspace import WorkspaceRead


class DashboardPeriodRead(BaseModel):
    start_at: datetime
    end_at: datetime


class DashboardWorkspaceRead(BaseModel):
    name: str
    plan: str | None = None
    subscription_status: str | None = None
    trial_days_remaining: int | None = None
    launched: bool
    ai_enabled: bool


class DashboardOperationsRead(BaseModel):
    open_conversations: int
    ai_handling_now: int
    human_handling_now: int
    waiting_customer: int
    waiting_approval: int
    handoff_pending: int
    sla_risks: int


class DashboardAIPerformanceRead(BaseModel):
    autonomous_resolution_rate: float | None = None
    handoff_rate: float
    policy_blocked: int
    execution_failures: int


class DashboardQueueRead(BaseModel):
    queue_id: UUID
    queue_name: str
    display_name: str
    active: int
    ai: int
    human: int
    waiting_approval: int
    sla_risks: int
    ai_handling_mode: str
    ai_enabled: bool
    active_assignments: int = 0
    available_agents: int = 0
    busy_agents: int = 0
    capacity_total: int = 0
    capacity_used: int = 0
    capacity_remaining: int = 0


class DashboardActivityRead(BaseModel):
    event: str
    label: str
    conversation_id: UUID | None = None
    ticket_id: UUID | None = None
    execution_id: UUID | None = None
    status: str
    occurred_at: datetime


class DashboardAttentionItemRead(BaseModel):
    type: str
    severity: str
    title: str
    count: int
    action_key: str


class CommandCenterRead(BaseModel):
    workspace: DashboardWorkspaceRead
    operations: DashboardOperationsRead
    ai_performance: DashboardAIPerformanceRead
    queues: list[DashboardQueueRead] = Field(default_factory=list)
    recent_activity: list[DashboardActivityRead] = Field(default_factory=list)
    attention: list[DashboardAttentionItemRead] = Field(default_factory=list)
    period: DashboardPeriodRead


class SupervisorWorkloadRead(BaseModel):
    active_agents: int
    available_agents: int
    active_conversations: int


class SupervisorApprovalsRead(BaseModel):
    waiting: int
    urgent: int


class SupervisorSLARead(BaseModel):
    at_risk: int
    breached: int


class SupervisorHandoffsRead(BaseModel):
    pending: int


class SupervisorAIRead(BaseModel):
    handling_now: int
    blocked: int
    failures: int


class SupervisorDashboardRead(BaseModel):
    workload: SupervisorWorkloadRead
    approvals: SupervisorApprovalsRead
    sla: SupervisorSLARead
    handoffs: SupervisorHandoffsRead
    ai: SupervisorAIRead
    queues: list[DashboardQueueRead] = Field(default_factory=list)
    attention: list[DashboardAttentionItemRead] = Field(default_factory=list)
    period: DashboardPeriodRead


class InboxItemRead(BaseModel):
    conversation_id: UUID
    ticket_id: UUID
    ticket_number: str
    customer_id: UUID
    customer_name: str | None = None
    customer_email: str | None = None
    latest_message_preview: str | None = None
    latest_message_timestamp: datetime | None = None
    unread: bool
    priority: str
    status: str
    queue_id: UUID | None = None
    queue_name: str | None = None
    assigned_agent_id: UUID | None = None
    assigned_agent_name: str | None = None
    owner_type: str
    runtime_state: str
    ai_activity_state: str | None = None
    waiting_approval: bool
    sla_status: str
    handoff_state: str | None = None
    channel: str
    support_channel_id: UUID | None = None
    support_channel_name: str | None = None
    tags: list[str] = Field(default_factory=list)
    updated_at: datetime


class InboxListRead(BaseModel):
    items: list[InboxItemRead]
    total: int
    page: int
    page_size: int
    total_pages: int


class ConversationOwnershipRead(BaseModel):
    type: str
    agent_id: UUID | None = None
    agent_name: str | None = None
    runtime_state: str
    changed_at: datetime | None = None


class ConversationAICapabilitiesRead(BaseModel):
    can_take_over: bool
    can_hand_back_to_ai: bool
    can_ask_ai: bool
    can_draft: bool
    can_summarize: bool
    can_investigate: bool
    can_resolve: bool


class ConversationLatestExecutionRead(BaseModel):
    id: UUID
    tool_name: str
    action_type: str
    status: str
    safe_summary: str | None = None
    approval_request_id: UUID | None = None
    updated_at: datetime


class ConversationApprovalCardRead(BaseModel):
    id: UUID
    type: str | None = None
    requested_action: str | None = None
    customer: str | None = None
    ticket_id: UUID
    ai_summary: str | None = None
    requested_at: datetime
    risk_context: str | None = None
    can_approve: bool
    can_reject: bool


class ConversationAIWorkspaceRead(BaseModel):
    available: bool
    working: bool
    summary: str | None = None
    current_goal: str | None = None
    activity: list[DashboardActivityRead] = Field(default_factory=list)
    latest_execution: ConversationLatestExecutionRead | None = None
    capabilities: ConversationAICapabilitiesRead


class ConversationWorkspaceRead(BaseModel):
    workspace: WorkspaceRead
    ownership: ConversationOwnershipRead
    ai: ConversationAIWorkspaceRead
    approvals: list[ConversationApprovalCardRead] = Field(default_factory=list)
