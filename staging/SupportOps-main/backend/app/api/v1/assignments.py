import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authorization import authorization_exception
from app.core.database import get_db_session
from app.core.exceptions import BusinessRuleError, ResourceConflictError
from app.core.tenant_context import (
    TenantAuthContext,
    TenantStaffContext,
    TenantSupervisorContext,
)
from app.models.tenant import TenantMembershipRole
from app.models.support_queue import QueueAIHandlingMode
from app.models.ticket_assignment import TicketAssignment
from app.schemas.assignment import (
    AgentQueueMembershipCreate,
    AgentQueueMembershipRead,
    AgentWorkloadRead,
    AssignNextRead,
    AssignNextRequest,
    EnqueueTicketRequest,
    AssignmentPreviewRead,
    AutomaticAssignmentRequest,
    ManualAssignmentRequest,
    QueueWorkloadRead,
    ReassignmentRequest,
    SupportAgentProfileCreate,
    SupportAgentProfileRead,
    SupportAgentProfileUpdate,
    SupportQueueCreate,
    SupportQueueRead,
    SupportQueueUpdate,
    TicketAssignmentEventRead,
    TicketAssignmentRead,
    TicketQueueEntryRead,
    UnassignmentRequest,
)
from app.services.assignment import AssignmentService


router = APIRouter(
    prefix="/assignments",
    tags=["Assignments"],
)

DatabaseSession = Annotated[
    AsyncSession,
    Depends(get_db_session),
]


async def _active_workloads_for_profiles(
    session: AsyncSession,
    profile_ids: list[uuid.UUID],
) -> dict[uuid.UUID, int]:
    if not profile_ids:
        return {}
    rows = (
        await session.execute(
            select(
                TicketAssignment.agent_profile_id,
                func.count(TicketAssignment.id),
            )
            .where(
                TicketAssignment.agent_profile_id.in_(profile_ids),
                TicketAssignment.status == "active",
            )
            .group_by(TicketAssignment.agent_profile_id)
        )
    ).all()
    return {profile_id: int(count) for profile_id, count in rows}


def _profile_to_read_with_workload(
    profile,
    workload: int,
    user_role: str,
) -> SupportAgentProfileRead:
    memberships = [
        AgentQueueMembershipRead(
            id=membership.id,
            created_at=membership.created_at,
            updated_at=membership.updated_at,
            agent_profile_id=membership.agent_profile_id,
            queue_id=membership.queue_id,
            queue_name=(membership.queue.name if membership.queue is not None else None),
            skill_level=membership.skill_level,
            responsibility_type=membership.responsibility_type,
            is_active=membership.is_active,
        )
        for membership in profile.memberships
    ]
    return SupportAgentProfileRead(
        id=profile.id,
        created_at=profile.created_at,
        updated_at=profile.updated_at,
        user_id=profile.user_id,
        user_full_name=profile.user.full_name,
        user_role=user_role,
        user_is_active=profile.user.is_active,
        availability_status=profile.availability_status,
        is_assignable=profile.is_assignable,
        max_active_assignments=profile.max_active_assignments,
        current_shift_started_at=profile.current_shift_started_at,
        active_workload=workload,
        queue_memberships=memberships,
    )


@router.get(
    "/queues",
    response_model=list[SupportQueueRead],
)
async def list_queues(
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> list[SupportQueueRead]:
    queues = await AssignmentService(session).list_queues(
        tenant_id=auth_context.tenant.id,
    )
    return [
        SupportQueueRead.model_validate(queue)
        for queue in queues
    ]


@router.post(
    "/queues",
    response_model=SupportQueueRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_queue(
    payload: SupportQueueCreate,
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
) -> SupportQueueRead:
    if (
        payload.ai_handling_mode != QueueAIHandlingMode.AI_ALLOWED
        and auth_context.role != TenantMembershipRole.ADMINISTRATOR
    ):
        raise authorization_exception(
            "Administrator access is required to configure queue AI handling.",
        )

    queue = await AssignmentService(session).create_queue(
        payload,
        tenant_id=auth_context.tenant.id,
    )
    return SupportQueueRead.model_validate(queue)


@router.get(
    "/queues/{queue_id}",
    response_model=SupportQueueRead,
)
async def get_queue(
    queue_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> SupportQueueRead:
    queue = await AssignmentService(session).get_queue(
        queue_id,
        tenant_id=auth_context.tenant.id,
    )
    return SupportQueueRead.model_validate(queue)


@router.patch(
    "/queues/{queue_id}",
    response_model=SupportQueueRead,
)
async def update_queue(
    queue_id: uuid.UUID,
    payload: SupportQueueUpdate,
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
) -> SupportQueueRead:
    if (
        "ai_handling_mode" in payload.model_fields_set
        and auth_context.role != TenantMembershipRole.ADMINISTRATOR
    ):
        raise authorization_exception(
            "Administrator access is required to configure queue AI handling.",
        )

    queue = await AssignmentService(session).update_queue(
        queue_id,
        payload,
        tenant_id=auth_context.tenant.id,
    )
    return SupportQueueRead.model_validate(queue)


@router.post(
    "/agents",
    response_model=SupportAgentProfileRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_agent_profile(
    payload: SupportAgentProfileCreate,
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
) -> SupportAgentProfileRead:
    service = AssignmentService(session)
    profile = await service.create_agent_profile(
        payload,
        tenant_id=auth_context.tenant.id,
    )
    return await service.profile_to_read(profile)


@router.get(
    "/agents",
    response_model=list[SupportAgentProfileRead],
)
async def list_agent_profiles(
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
) -> list[SupportAgentProfileRead]:
    service = AssignmentService(session)
    profiles = await service.list_agent_profiles(
        tenant_id=auth_context.tenant.id,
    )
    workloads = await _active_workloads_for_profiles(
        session,
        [profile.id for profile in profiles],
    )
    roles = await service.tenant_roles_by_user(
        tenant_id=auth_context.tenant.id,
        user_ids=[profile.user_id for profile in profiles],
    )
    return [
        _profile_to_read_with_workload(
            profile,
            workloads.get(profile.id, 0),
            roles[profile.user_id].value,
        )
        for profile in profiles
    ]


@router.get(
    "/agents/{agent_profile_id}",
    response_model=SupportAgentProfileRead,
)
async def get_agent_profile(
    agent_profile_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> SupportAgentProfileRead:
    service = AssignmentService(session)
    profile = await service.get_agent_profile(
        agent_profile_id,
        tenant_id=auth_context.tenant.id,
    )
    if (
        auth_context.role == TenantMembershipRole.SUPPORT_AGENT
        and profile.user_id != auth_context.user.id
    ):
        raise authorization_exception(
            "Support agents can read only their own profile.",
        )
    return await service.profile_to_read(profile)


@router.patch(
    "/agents/{agent_profile_id}",
    response_model=SupportAgentProfileRead,
)
async def update_agent_profile(
    agent_profile_id: uuid.UUID,
    payload: SupportAgentProfileUpdate,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> SupportAgentProfileRead:
    service = AssignmentService(session)
    profile = await service.get_agent_profile(
        agent_profile_id,
        tenant_id=auth_context.tenant.id,
    )
    if (
        auth_context.role == TenantMembershipRole.SUPPORT_AGENT
        and profile.user_id != auth_context.user.id
    ):
        raise authorization_exception(
            "Support agents can update only their own availability.",
        )
    if (
        auth_context.role == TenantMembershipRole.SUPPORT_AGENT
        and (
            "is_assignable" in payload.model_fields_set
            or "max_active_assignments" in payload.model_fields_set
        )
    ):
        raise authorization_exception(
            "Only supervisors or administrators can update capacity.",
        )
    updated = await service.update_agent_availability(
        agent_profile_id,
        payload,
        tenant_id=auth_context.tenant.id,
    )
    return await service.profile_to_read(updated)


@router.post(
    "/agents/{agent_profile_id}/queues",
    response_model=AgentQueueMembershipRead,
    status_code=status.HTTP_201_CREATED,
)
async def add_agent_to_queue(
    agent_profile_id: uuid.UUID,
    payload: AgentQueueMembershipCreate,
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
) -> AgentQueueMembershipRead:
    membership = await AssignmentService(session).add_agent_to_queue(
        agent_profile_id,
        payload,
        tenant_id=auth_context.tenant.id,
    )
    return AgentQueueMembershipRead.model_validate(membership)


@router.delete(
    "/agents/{agent_profile_id}/queues/{queue_id}",
    response_model=AgentQueueMembershipRead,
)
async def remove_agent_from_queue(
    agent_profile_id: uuid.UUID,
    queue_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
) -> AgentQueueMembershipRead:
    membership = await AssignmentService(session).remove_agent_from_queue(
        agent_profile_id,
        queue_id,
        tenant_id=auth_context.tenant.id,
    )
    return AgentQueueMembershipRead.model_validate(membership)


@router.get(
    "/tickets/{ticket_id}",
    response_model=TicketAssignmentRead,
)
async def get_ticket_assignment(
    ticket_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> TicketAssignmentRead:
    service = AssignmentService(session)
    assignment = await service.get_ticket_assignment(
        ticket_id,
        tenant_id=auth_context.tenant.id,
    )
    return service.assignment_to_read(assignment)


@router.post(
    "/tickets/{ticket_id}/preview",
    response_model=AssignmentPreviewRead,
)
async def preview_ticket_assignment(
    ticket_id: uuid.UUID,
    payload: AutomaticAssignmentRequest,
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
) -> AssignmentPreviewRead:
    try:
        return await AssignmentService(session).preview_assignment(
            ticket_id=ticket_id,
            explicit_queue_id=payload.queue_id,
            tenant_id=auth_context.tenant.id,
        )
    except (BusinessRuleError, ResourceConflictError) as exc:
        return AssignmentPreviewRead(
            ticket_id=ticket_id,
            error=str(exc)
        )


@router.post(
    "/tickets/{ticket_id}/auto-assign",
    response_model=TicketAssignmentRead,
)
async def auto_assign_ticket(
    ticket_id: uuid.UUID,
    payload: AutomaticAssignmentRequest,
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
) -> TicketAssignmentRead:
    service = AssignmentService(session)
    assignment, created = await service.assign_ticket_automatically(
        ticket_id=ticket_id,
        actor_user_id=auth_context.user.id,
        explicit_queue_id=payload.queue_id,
        reason=payload.reason,
        tenant_id=auth_context.tenant.id,
    )
    return service.assignment_to_read(
        assignment,
        created=created,
    )


@router.post(
    "/tickets/{ticket_id}/enqueue",
    response_model=TicketQueueEntryRead,
)
async def enqueue_ticket(
    ticket_id: uuid.UUID,
    payload: EnqueueTicketRequest,
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
) -> TicketQueueEntryRead:
    service = AssignmentService(session)
    entry = await service.enqueue_ticket(
        ticket_id=ticket_id,
        actor_user_id=auth_context.user.id,
        explicit_queue_id=payload.queue_id,
        reason=payload.reason,
        tenant_id=auth_context.tenant.id,
    )
    return service.queue_entry_to_read(entry)


@router.post(
    "/queues/{queue_id}/assign-next",
    response_model=AssignNextRead,
)
async def assign_next_from_queue(
    queue_id: uuid.UUID,
    payload: AssignNextRequest,
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
) -> AssignNextRead:
    service = AssignmentService(session)
    entry, assignment, error = await service.assign_next_from_queue(
        queue_id=queue_id,
        actor_user_id=auth_context.user.id,
        reason=payload.reason,
        tenant_id=auth_context.tenant.id,
    )
    return AssignNextRead(
        queue_entry=service.queue_entry_to_read(entry) if entry else None,
        assignment=service.assignment_to_read(assignment) if assignment else None,
        error=error,
    )


@router.post(
    "/tickets/{ticket_id}/manual-assign",
    response_model=TicketAssignmentRead,
)
async def manually_assign_ticket(
    ticket_id: uuid.UUID,
    payload: ManualAssignmentRequest,
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
) -> TicketAssignmentRead:
    service = AssignmentService(session)
    assignment, created = await service.assign_ticket_manually(
        ticket_id=ticket_id,
        queue_id=payload.queue_id,
        agent_profile_id=payload.agent_profile_id,
        actor_user_id=auth_context.user.id,
        reason=payload.reason,
        override_membership=payload.override_membership,
        override_capacity=payload.override_capacity,
        tenant_id=auth_context.tenant.id,
    )
    return service.assignment_to_read(
        assignment,
        created=created,
    )


@router.post(
    "/tickets/{ticket_id}/reassign",
    response_model=TicketAssignmentRead,
)
async def reassign_ticket(
    ticket_id: uuid.UUID,
    payload: ReassignmentRequest,
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
) -> TicketAssignmentRead:
    service = AssignmentService(session)
    assignment = await service.reassign_ticket(
        ticket_id=ticket_id,
        queue_id=payload.queue_id,
        agent_profile_id=payload.agent_profile_id,
        actor_user_id=auth_context.user.id,
        reason=payload.reason,
        override_membership=payload.override_membership,
        override_capacity=payload.override_capacity,
        tenant_id=auth_context.tenant.id,
    )
    return service.assignment_to_read(assignment)


@router.post(
    "/tickets/{ticket_id}/unassign",
    response_model=TicketAssignmentRead,
)
async def unassign_ticket(
    ticket_id: uuid.UUID,
    payload: UnassignmentRequest,
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
) -> TicketAssignmentRead:
    service = AssignmentService(session)
    assignment = await service.unassign_ticket(
        ticket_id=ticket_id,
        actor_user_id=auth_context.user.id,
        reason=payload.reason,
        tenant_id=auth_context.tenant.id,
    )
    return service.assignment_to_read(assignment)


@router.get(
    "/tickets/{ticket_id}/history",
    response_model=list[TicketAssignmentEventRead],
)
async def list_assignment_history(
    ticket_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> list[TicketAssignmentEventRead]:
    service = AssignmentService(session)
    events = await service.list_assignment_history(
        ticket_id,
        tenant_id=auth_context.tenant.id,
    )
    return [
        service.event_to_read(event)
        for event in events
    ]


@router.get(
    "/queues/{queue_id}/workload",
    response_model=QueueWorkloadRead,
)
async def get_queue_workload(
    queue_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
) -> QueueWorkloadRead:
    workload = await AssignmentService(session).list_queue_workload(
        queue_id,
        tenant_id=auth_context.tenant.id,
    )
    return QueueWorkloadRead(**workload)


@router.get(
    "/agents/{agent_profile_id}/workload",
    response_model=AgentWorkloadRead,
)
async def get_agent_workload(
    agent_profile_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantAuthContext,
) -> AgentWorkloadRead:
    service = AssignmentService(session)
    profile = await service.get_agent_profile(
        agent_profile_id,
        tenant_id=auth_context.tenant.id,
    )
    if auth_context.role == TenantMembershipRole.CUSTOMER:
        raise authorization_exception("Customers cannot inspect workload.")
    if (
        auth_context.role == TenantMembershipRole.SUPPORT_AGENT
        and profile.user_id != auth_context.user.id
    ):
        raise authorization_exception(
            "Support agents can inspect only their own workload.",
        )
    workload = await service.list_agent_workload(
        agent_profile_id,
        tenant_id=auth_context.tenant.id,
    )
    return AgentWorkloadRead(**workload)
