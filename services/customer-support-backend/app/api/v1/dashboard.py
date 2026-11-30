import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db_session
from app.core.tenant_context import (
    TenantAdministratorContext,
    TenantStaffContext,
    TenantSupervisorContext,
)
from app.models.conversation import ConversationOwnerType, ConversationRuntimeState
from app.models.ticket import TicketPriority, TicketStatus
from app.schemas.dashboard import (
    CommandCenterRead,
    ConversationWorkspaceRead,
    InboxListRead,
    SupervisorDashboardRead,
)
from app.services.dashboard_query import DashboardQueryService


router = APIRouter(
    prefix="/dashboard",
    tags=["Dashboard"],
)

DatabaseSession = Annotated[
    AsyncSession,
    Depends(get_db_session),
]


async def _window_filters(
    start_at: Annotated[datetime | None, Query()] = None,
    end_at: Annotated[datetime | None, Query()] = None,
) -> dict[str, datetime | None]:
    return {"start_at": start_at, "end_at": end_at}


@router.get(
    "/command-center",
    response_model=CommandCenterRead,
)
async def get_command_center(
    session: DatabaseSession,
    auth_context: TenantAdministratorContext,
    filters: Annotated[dict[str, datetime | None], Depends(_window_filters)],
) -> CommandCenterRead:
    return await DashboardQueryService(session).command_center(
        tenant=auth_context.tenant,
        **filters,
    )


@router.get(
    "/supervisor",
    response_model=SupervisorDashboardRead,
)
async def get_supervisor_dashboard(
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
    filters: Annotated[dict[str, datetime | None], Depends(_window_filters)],
) -> SupervisorDashboardRead:
    return await DashboardQueryService(session).supervisor_dashboard(
        tenant=auth_context.tenant,
        **filters,
    )


@router.get(
    "/inbox",
    response_model=InboxListRead,
)
async def get_dashboard_inbox(
    session: DatabaseSession,
    auth_context: TenantStaffContext,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
    assigned_to_me: bool | None = None,
    unassigned: bool | None = None,
    owner_type: ConversationOwnerType | None = None,
    runtime_state: ConversationRuntimeState | None = None,
    waiting_approval: bool | None = None,
    handoff_pending: bool | None = None,
    waiting_customer: bool | None = None,
    sla_risk: bool | None = None,
    queue_id: uuid.UUID | None = None,
    channel_id: uuid.UUID | None = None,
    priority: TicketPriority | None = None,
    status: TicketStatus | None = None,
) -> InboxListRead:
    return await DashboardQueryService(session).inbox(
        tenant_id=auth_context.tenant.id,
        current_user=auth_context.user,
        current_role=auth_context.role,
        page=page,
        page_size=page_size,
        assigned_to_me=assigned_to_me,
        unassigned=unassigned,
        owner_type=owner_type,
        runtime_state=runtime_state,
        waiting_approval=waiting_approval,
        handoff_pending=handoff_pending,
        waiting_customer=waiting_customer,
        sla_risk=sla_risk,
        queue_id=queue_id,
        channel_id=channel_id,
        priority=priority,
        status=status,
    )


@router.get(
    "/conversations/{conversation_id}/workspace",
    response_model=ConversationWorkspaceRead,
)
async def get_conversation_workspace(
    conversation_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> ConversationWorkspaceRead:
    return await DashboardQueryService(session).conversation_workspace(
        conversation_id=conversation_id,
        tenant_id=auth_context.tenant.id,
        current_user=auth_context.user,
        current_role=auth_context.role,
    )
