from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.support_queue import QueueAIHandlingMode
from app.schemas.common import EntitySchema


class ImmutableEntitySchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime


class SupportQueueCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    display_name: str = Field(min_length=2, max_length=255)
    description: str | None = None
    is_active: bool = True
    requires_supervisor: bool = False
    ai_handling_mode: QueueAIHandlingMode = QueueAIHandlingMode.AI_ALLOWED
    max_active_assignments_per_agent: int | None = Field(
        default=10,
        gt=0,
    )


class SupportQueueUpdate(BaseModel):
    display_name: str | None = Field(
        default=None,
        min_length=2,
        max_length=255,
    )
    description: str | None = None
    is_active: bool | None = None
    requires_supervisor: bool | None = None
    ai_handling_mode: QueueAIHandlingMode | None = None
    max_active_assignments_per_agent: int | None = Field(
        default=None,
        gt=0,
    )


class SupportQueueRead(EntitySchema):
    name: str
    display_name: str
    description: str | None
    is_active: bool
    requires_supervisor: bool
    ai_handling_mode: QueueAIHandlingMode
    max_active_assignments_per_agent: int | None

    model_config = ConfigDict(
        from_attributes=True,
        use_enum_values=True,
    )


class SupportAgentProfileCreate(BaseModel):
    user_id: UUID
    availability_status: str = "offline"
    is_assignable: bool = True
    max_active_assignments: int | None = Field(
        default=10,
        gt=0,
    )
    current_shift_started_at: datetime | None = None


class SupportAgentProfileUpdate(BaseModel):
    availability_status: str | None = None
    is_assignable: bool | None = None
    max_active_assignments: int | None = Field(
        default=None,
        gt=0,
    )
    current_shift_started_at: datetime | None = None


class AgentQueueMembershipCreate(BaseModel):
    queue_id: UUID
    skill_level: str = "standard"
    responsibility_type: str = "secondary"
    is_active: bool = True


class AgentQueueMembershipRead(EntitySchema):
    agent_profile_id: UUID
    queue_id: UUID
    queue_name: str | None = None
    skill_level: str
    responsibility_type: str
    is_active: bool


class SupportAgentProfileRead(EntitySchema):
    user_id: UUID
    user_full_name: str
    user_role: str
    user_is_active: bool
    availability_status: str
    is_assignable: bool
    max_active_assignments: int | None
    current_shift_started_at: datetime | None
    active_workload: int = 0
    queue_memberships: list[AgentQueueMembershipRead] = []


class ManualAssignmentRequest(BaseModel):
    queue_id: UUID
    agent_profile_id: UUID
    reason: str | None = None
    override_membership: bool = False
    override_capacity: bool = False


class AutomaticAssignmentRequest(BaseModel):
    queue_id: UUID | None = None
    reason: str | None = None


class ReassignmentRequest(BaseModel):
    queue_id: UUID
    agent_profile_id: UUID
    reason: str | None = None
    override_membership: bool = False
    override_capacity: bool = False


class UnassignmentRequest(BaseModel):
    reason: str | None = None


class TicketAssignmentRead(EntitySchema):
    ticket_id: UUID
    queue_id: UUID
    queue_name: str
    agent_profile_id: UUID
    agent_user_id: UUID
    agent_full_name: str
    assigned_by_user_id: UUID | None
    assignment_source: str
    assignment_reason: str | None
    status: str
    assigned_at: datetime
    unassigned_at: datetime | None
    created: bool = True


class TicketQueueEntryRead(EntitySchema):
    ticket_id: UUID
    queue_id: UUID
    queue_name: str
    status: str
    required_support_role: str | None
    priority_rank: int
    sla_risk_rank: int
    scheduling_reason: str | None
    assignment_method: str
    metadata_json: dict[str, object]
    entered_at: datetime
    assigned_at: datetime | None


class AssignmentCandidateRead(BaseModel):
    agent_profile_id: UUID
    agent_user_id: UUID
    agent_full_name: str
    user_role: str
    skill_level: str
    responsibility_type: str
    active_workload: int
    weighted_workload: float = 0.0
    capacity: int
    remaining_capacity: int
    last_assigned_at: datetime | None = None
    recent_assignment_count: int = 0


class AssignmentPreviewRead(BaseModel):
    ticket_id: UUID
    recommended_queue: str | None = None
    selected_queue: SupportQueueRead | None = None
    eligible_agents: list[AssignmentCandidateRead] = []
    selected_agent: AssignmentCandidateRead | None = None
    current_workload: int = 0
    capacity: int | None = None
    selection_reason: str = ""
    warnings: list[str] = []
    error: str | None = None


class EnqueueTicketRequest(BaseModel):
    queue_id: UUID | None = None
    reason: str | None = None


class AssignNextRequest(BaseModel):
    reason: str | None = None


class AssignNextRead(BaseModel):
    queue_entry: TicketQueueEntryRead | None = None
    assignment: TicketAssignmentRead | None = None
    error: str | None = None


class TicketAssignmentEventRead(ImmutableEntitySchema):
    ticket_id: UUID
    assignment_id: UUID | None
    event_type: str
    from_queue_id: UUID | None
    to_queue_id: UUID | None
    from_agent_profile_id: UUID | None
    to_agent_profile_id: UUID | None
    actor_user_id: UUID | None
    reason: str | None
    metadata_json: dict[str, object]


class QueueWorkloadRead(BaseModel):
    queue: SupportQueueRead
    active_assignment_count: int
    unassigned_waiting_count: int | None = None
    available_agent_count: int
    busy_agent_count: int
    capacity_total: int
    capacity_used: int
    capacity_remaining: int


class AgentWorkloadRead(BaseModel):
    agent: SupportAgentProfileRead
    active_assignments: int
    capacity: int
    remaining_capacity: int
    availability: str
    queue_memberships: list[AgentQueueMembershipRead]
    oldest_assigned_ticket_age_seconds: int | None
