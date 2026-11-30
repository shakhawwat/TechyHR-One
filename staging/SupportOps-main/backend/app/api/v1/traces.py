import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authorization import authorization_exception
from app.core.database import get_db_session
from app.core.exceptions import ResourceNotFoundError
from app.core.tenant_context import TenantStaffContext
from app.models.tenant import TenantMembershipRole
from app.models.agent_run import AgentRun
from app.models.ticket import Ticket
from app.models.user import User
from app.schemas.trace import AgentRunTraceRead, TicketTimelineRead, TraceStepDetailRead
from app.services.agent_trace import AgentTraceService


router = APIRouter(
    prefix="/traces",
    tags=["Agent Traces"],
)

DatabaseSession = Annotated[
    AsyncSession,
    Depends(get_db_session),
]


async def _ensure_trace_access(
    session: AsyncSession,
    current_user: User,
    *,
    role: TenantMembershipRole,
    tenant_id: uuid.UUID,
    ticket_id: uuid.UUID | None = None,
    agent_run_id: uuid.UUID | None = None,
) -> uuid.UUID:
    if role in {
        TenantMembershipRole.SUPERVISOR,
        TenantMembershipRole.ADMINISTRATOR,
    }:
        if ticket_id is not None:
            ticket_result = await session.execute(
                select(Ticket).where(
                    Ticket.id == ticket_id,
                    Ticket.tenant_id == tenant_id,
                )
            )
            ticket = ticket_result.scalar_one_or_none()
            if ticket is None:
                raise ResourceNotFoundError("Ticket not found.")
            return ticket_id
        run_result = await session.execute(
            select(AgentRun)
            .join(Ticket, Ticket.id == AgentRun.ticket_id)
            .where(
                AgentRun.id == agent_run_id,
                Ticket.tenant_id == tenant_id,
            )
        )
        run = run_result.scalar_one_or_none()
        if run is None:
            raise ResourceNotFoundError("Agent run not found.")
        return run.ticket_id

    if role != TenantMembershipRole.SUPPORT_AGENT:
        raise authorization_exception("Customers cannot access traces.")

    resolved_ticket_id = ticket_id
    if resolved_ticket_id is None:
        run_result = await session.execute(
            select(AgentRun)
            .join(Ticket, Ticket.id == AgentRun.ticket_id)
            .where(
                AgentRun.id == agent_run_id,
                Ticket.tenant_id == tenant_id,
            )
        )
        run = run_result.scalar_one_or_none()
        if run is None:
            raise ResourceNotFoundError("Agent run not found.")
        resolved_ticket_id = run.ticket_id

    ticket_result = await session.execute(
        select(Ticket).where(
            Ticket.id == resolved_ticket_id,
            Ticket.tenant_id == tenant_id,
        )
    )
    ticket = ticket_result.scalar_one_or_none()
    if ticket is None:
        raise ResourceNotFoundError("Ticket not found.")
    if ticket.assigned_to_id != current_user.id:
        raise authorization_exception("Support agents can view only assigned ticket traces.")
    return resolved_ticket_id


@router.get(
    "/agent-runs/{agent_run_id}",
    response_model=AgentRunTraceRead,
)
async def get_agent_run_trace(
    agent_run_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> AgentRunTraceRead:
    await _ensure_trace_access(
        session,
        auth_context.user,
        role=auth_context.role,
        tenant_id=auth_context.tenant.id,
        agent_run_id=agent_run_id,
    )
    trace = await AgentTraceService(session).get_agent_run_trace(agent_run_id)
    return AgentRunTraceRead.model_validate(trace)


@router.get(
    "/agent-runs/{agent_run_id}/steps/{step_id}",
    response_model=TraceStepDetailRead,
)
async def get_agent_run_step_detail(
    agent_run_id: uuid.UUID,
    step_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> TraceStepDetailRead:
    await _ensure_trace_access(
        session,
        auth_context.user,
        role=auth_context.role,
        tenant_id=auth_context.tenant.id,
        agent_run_id=agent_run_id,
    )
    detail = await AgentTraceService(session).get_step_detail(
        agent_run_id=agent_run_id,
        step_id=step_id,
    )
    return TraceStepDetailRead.model_validate(detail)


@router.get(
    "/tickets/{ticket_id}",
    response_model=TicketTimelineRead,
)
async def get_ticket_timeline(
    ticket_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
    limit: Annotated[int | None, Query(ge=1)] = None,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> TicketTimelineRead:
    await _ensure_trace_access(
        session,
        auth_context.user,
        role=auth_context.role,
        tenant_id=auth_context.tenant.id,
        ticket_id=ticket_id,
    )
    timeline = await AgentTraceService(session).get_ticket_timeline(
        ticket_id,
        limit=limit,
        offset=offset,
    )
    return TicketTimelineRead.model_validate(timeline)
