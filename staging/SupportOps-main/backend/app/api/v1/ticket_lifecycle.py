import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authorization import (
    authorization_exception,
)
from app.core.database import get_db_session
from app.core.tenant_context import TenantAuthContext, TenantSupervisorContext
from app.models.tenant import TenantMembershipRole
from app.models.user import UserRole
from app.schemas.ticket import TicketRead
from app.schemas.ticket_lifecycle import (
    TicketCloseRequest,
    TicketLifecycleEventRead,
    TicketLifecycleRead,
    TicketReopenRequest,
    TicketResolveRequest,
    TicketTransitionRequest,
    TicketTransitionResultRead,
    TicketWaitForApprovalRequest,
    TicketWaitForCustomerRequest,
)
from app.services.ticket import TicketService
from app.services.ticket_lifecycle import (
    TicketLifecycleService,
    TicketTransitionResult,
    can_staff_transition_ticket,
)


router = APIRouter(
    prefix="/tickets",
    tags=["Ticket Lifecycle"],
)

DatabaseSession = Annotated[
    AsyncSession,
    Depends(get_db_session),
]


def result_to_read(result: TicketTransitionResult) -> TicketTransitionResultRead:
    return TicketTransitionResultRead(
        ticket=TicketRead.model_validate(result.ticket),
        event=(
            TicketLifecycleEventRead.model_validate(result.event)
            if result.event is not None
            else None
        ),
        changed=result.changed,
        previous_status=result.previous_status,
        current_status=result.current_status,
        transition_reason=result.transition_reason,
    )


async def ensure_lifecycle_access(
    *,
    ticket_id: uuid.UUID,
    session: AsyncSession,
    auth_context,
    supervisor_only: bool = False,
) -> None:
    current_user = auth_context.user
    if auth_context.role == TenantMembershipRole.CUSTOMER:
        raise authorization_exception(
            "Customers cannot manage internal ticket lifecycle.",
        )
    ticket = await TicketService(session).get_ticket_for_tenant(
        ticket_id=ticket_id,
        tenant_id=auth_context.tenant.id,
    )
    if supervisor_only:
        return
    if not can_staff_transition_ticket(
        role=UserRole(auth_context.role.value),
        user_id=current_user.id,
        ticket=ticket,
    ):
        raise authorization_exception(
            "Support agents can transition only tickets assigned to them.",
        )


@router.get(
    "/{ticket_id}/lifecycle",
    response_model=TicketLifecycleRead,
)
async def get_lifecycle(
    ticket_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantAuthContext,
) -> TicketLifecycleRead:
    await ensure_lifecycle_access(
        ticket_id=ticket_id,
        session=session,
        auth_context=auth_context,
    )
    ticket = await TicketLifecycleService(session).get_current_state(ticket_id)
    return TicketLifecycleRead(
        ticket_id=ticket.id,
        status=ticket.status,
        feedback_state=ticket.feedback_state,
        resolved_at=ticket.resolved_at,
        closed_at=ticket.closed_at,
        reopened_at=ticket.reopened_at,
        resolution_code=ticket.resolution_code,
        resolution_summary=ticket.resolution_summary,
        closure_reason=ticket.closure_reason,
        last_status_changed_at=ticket.last_status_changed_at,
    )


@router.get(
    "/{ticket_id}/lifecycle/history",
    response_model=list[TicketLifecycleEventRead],
)
async def lifecycle_history(
    ticket_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantAuthContext,
    newest_first: bool = False,
    limit: int = Query(default=100, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[TicketLifecycleEventRead]:
    await ensure_lifecycle_access(
        ticket_id=ticket_id,
        session=session,
        auth_context=auth_context,
    )
    events = await TicketLifecycleService(session).list_history(
        ticket_id,
        newest_first=newest_first,
        limit=limit,
        offset=offset,
    )
    return [
        TicketLifecycleEventRead.model_validate(event)
        for event in events
    ]


@router.post(
    "/{ticket_id}/triage",
    response_model=TicketTransitionResultRead,
)
async def triage_ticket(
    ticket_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
) -> TicketTransitionResultRead:
    await ensure_lifecycle_access(
        ticket_id=ticket_id,
        session=session,
        auth_context=auth_context,
        supervisor_only=True,
    )
    result = await TicketLifecycleService(session).triage(
        ticket_id=ticket_id,
        actor_user_id=auth_context.user.id,
    )
    return result_to_read(result)


@router.post(
    "/{ticket_id}/start-work",
    response_model=TicketTransitionResultRead,
)
async def start_work(
    ticket_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantAuthContext,
) -> TicketTransitionResultRead:
    await ensure_lifecycle_access(
        ticket_id=ticket_id,
        session=session,
        auth_context=auth_context,
    )
    result = await TicketLifecycleService(session).start_work(
        ticket_id=ticket_id,
        actor_user_id=auth_context.user.id,
    )
    return result_to_read(result)


@router.post(
    "/{ticket_id}/wait-for-customer",
    response_model=TicketTransitionResultRead,
)
async def wait_for_customer(
    ticket_id: uuid.UUID,
    payload: TicketWaitForCustomerRequest,
    session: DatabaseSession,
    auth_context: TenantAuthContext,
) -> TicketTransitionResultRead:
    await ensure_lifecycle_access(
        ticket_id=ticket_id,
        session=session,
        auth_context=auth_context,
    )
    result = await TicketLifecycleService(session).wait_for_customer(
        ticket_id=ticket_id,
        actor_user_id=auth_context.user.id,
        reason=payload.reason,
    )
    return result_to_read(result)


@router.post(
    "/{ticket_id}/wait-for-approval",
    response_model=TicketTransitionResultRead,
)
async def wait_for_approval(
    ticket_id: uuid.UUID,
    payload: TicketWaitForApprovalRequest,
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
) -> TicketTransitionResultRead:
    await ensure_lifecycle_access(
        ticket_id=ticket_id,
        session=session,
        auth_context=auth_context,
        supervisor_only=True,
    )
    result = await TicketLifecycleService(session).wait_for_approval(
        ticket_id=ticket_id,
        actor_user_id=auth_context.user.id,
        reason=payload.reason,
    )
    return result_to_read(result)


@router.post(
    "/{ticket_id}/resolve",
    response_model=TicketTransitionResultRead,
)
async def resolve_ticket(
    ticket_id: uuid.UUID,
    payload: TicketResolveRequest,
    session: DatabaseSession,
    auth_context: TenantAuthContext,
) -> TicketTransitionResultRead:
    await ensure_lifecycle_access(
        ticket_id=ticket_id,
        session=session,
        auth_context=auth_context,
    )
    result = await TicketLifecycleService(session).resolve(
        ticket_id=ticket_id,
        actor_user_id=auth_context.user.id,
        resolution_code=payload.resolution_code,
        resolution_summary=payload.resolution_summary,
    )
    return result_to_read(result)


@router.post(
    "/{ticket_id}/close",
    response_model=TicketTransitionResultRead,
)
async def close_ticket(
    ticket_id: uuid.UUID,
    payload: TicketCloseRequest,
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
) -> TicketTransitionResultRead:
    await ensure_lifecycle_access(
        ticket_id=ticket_id,
        session=session,
        auth_context=auth_context,
        supervisor_only=True,
    )
    result = await TicketLifecycleService(session).close(
        ticket_id=ticket_id,
        actor_user_id=auth_context.user.id,
        closure_reason=payload.closure_reason,
        reason=payload.reason,
    )
    return result_to_read(result)


@router.post(
    "/{ticket_id}/reopen",
    response_model=TicketTransitionResultRead,
)
async def reopen_ticket(
    ticket_id: uuid.UUID,
    payload: TicketReopenRequest,
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
) -> TicketTransitionResultRead:
    await ensure_lifecycle_access(
        ticket_id=ticket_id,
        session=session,
        auth_context=auth_context,
        supervisor_only=True,
    )
    result = await TicketLifecycleService(session).reopen(
        ticket_id=ticket_id,
        actor_user_id=auth_context.user.id,
        reason=payload.reason,
    )
    return result_to_read(result)


@router.post(
    "/{ticket_id}/transition",
    response_model=TicketTransitionResultRead,
)
async def transition_ticket(
    ticket_id: uuid.UUID,
    payload: TicketTransitionRequest,
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
) -> TicketTransitionResultRead:
    await ensure_lifecycle_access(
        ticket_id=ticket_id,
        session=session,
        auth_context=auth_context,
        supervisor_only=True,
    )
    result = await TicketLifecycleService(session).transition(
        ticket_id=ticket_id,
        to_status=payload.to_status,
        actor_user_id=auth_context.user.id,
        source="manual",
        reason=payload.reason,
    )
    return result_to_read(result)
