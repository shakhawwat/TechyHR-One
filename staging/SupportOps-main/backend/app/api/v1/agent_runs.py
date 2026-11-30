import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db_session
from app.core.tenant_context import TenantStaffContext
from app.models.agent_run import AgentRiskLevel, AgentRunStatus
from app.schemas.agent import AgentRunListResponse
from app.services.agent_run_query import AgentRunQueryService


router = APIRouter(
    prefix="/agent-runs",
    tags=["Agent Runs"],
)

DatabaseSession = Annotated[
    AsyncSession,
    Depends(get_db_session),
]


@router.get(
    "",
    response_model=AgentRunListResponse,
)
async def list_agent_runs(
    session: DatabaseSession,
    auth_context: TenantStaffContext,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    search: str | None = Query(default=None, min_length=1, max_length=100),
    status: AgentRunStatus | None = None,
    intent: str | None = Query(default=None, min_length=1, max_length=100),
    risk_level: AgentRiskLevel | None = None,
    ticket_id: uuid.UUID | None = None,
    customer_id: uuid.UUID | None = None,
    requires_approval: bool | None = None,
    has_error: bool | None = None,
    created_from: datetime | None = None,
    created_to: datetime | None = None,
    sort_by: Literal[
        "created_at",
        "started_at",
        "completed_at",
        "status",
        "risk_level",
    ] = "created_at",
    sort_order: Literal["asc", "desc"] = "desc",
) -> AgentRunListResponse:
    return await AgentRunQueryService(session).list_agent_runs(
        current_user=auth_context.user,
        current_role=auth_context.role,
        tenant_id=auth_context.tenant.id,
        page=page,
        page_size=page_size,
        search=search,
        status=status,
        intent=intent,
        risk_level=risk_level,
        ticket_id=ticket_id,
        customer_id=customer_id,
        requires_approval=requires_approval,
        has_error=has_error,
        created_from=created_from,
        created_to=created_to,
        sort_by=sort_by,
        sort_order=sort_order,
    )
