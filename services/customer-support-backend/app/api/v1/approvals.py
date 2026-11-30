import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db_session
from app.core.tenant_context import TenantStaffContext
from app.models.agent_run import AgentRiskLevel
from app.models.approval_request import ApprovalStatus
from app.schemas.agent import ApprovalListResponse
from app.services.approval_query import ApprovalQueryService


router = APIRouter(
    prefix="/approvals",
    tags=["Approvals"],
)

DatabaseSession = Annotated[
    AsyncSession,
    Depends(get_db_session),
]


@router.get(
    "",
    response_model=ApprovalListResponse,
)
async def list_approvals(
    session: DatabaseSession,
    auth_context: TenantStaffContext,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    search: str | None = Query(default=None, min_length=1, max_length=100),
    status: ApprovalStatus | None = None,
    action_type: str | None = Query(default=None, min_length=1, max_length=100),
    queue_id: uuid.UUID | None = None,
    ticket_id: uuid.UUID | None = None,
    customer_id: uuid.UUID | None = None,
    agent_run_id: uuid.UUID | None = None,
    requested_by_user_id: uuid.UUID | None = None,
    reviewed_by_user_id: uuid.UUID | None = None,
    risk_level: AgentRiskLevel | None = None,
    created_from: datetime | None = None,
    created_to: datetime | None = None,
    reviewed_from: datetime | None = None,
    reviewed_to: datetime | None = None,
    sort_by: Literal[
        "created_at",
        "reviewed_at",
        "status",
        "action_type",
        "risk_level",
    ] = "created_at",
    sort_order: Literal["asc", "desc"] = "desc",
) -> ApprovalListResponse:
    return await ApprovalQueryService(session).list_approvals(
        current_user=auth_context.user,
        current_role=auth_context.role,
        tenant_id=auth_context.tenant.id,
        page=page,
        page_size=page_size,
        search=search,
        status=status,
        action_type=action_type,
        queue_id=queue_id,
        ticket_id=ticket_id,
        customer_id=customer_id,
        agent_run_id=agent_run_id,
        requested_by_user_id=requested_by_user_id,
        reviewed_by_user_id=reviewed_by_user_id,
        risk_level=risk_level,
        created_from=created_from,
        created_to=created_to,
        reviewed_from=reviewed_from,
        reviewed_to=reviewed_to,
        sort_by=sort_by,
        sort_order=sort_order,
    )
