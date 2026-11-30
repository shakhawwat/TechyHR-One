from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db_session
from app.core.tenant_context import TenantSupervisorContext
from app.schemas.analytics import (
    AgentMetricsRead,
    AgentRunMetricsRead,
    AnalyticsOverviewRead,
    ApprovalMetricsRead,
    MemoryMetricsRead,
    QueueMetricsRead,
    SafetyMetricsRead,
    SLAMetricsRead,
    TicketMetricsRead,
)
from app.schemas.tool_execution import AIOperationsOverviewRead
from app.services.action_execution import ActionExecutionService
from app.services.analytics import AnalyticsService
from app.services.analytics_trends import TicketTrendService
from app.services.workforce_analytics import WorkforceAnalyticsService


router = APIRouter(
    prefix="/analytics",
    tags=["Analytics"],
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
    "/overview",
    response_model=AnalyticsOverviewRead,
)
async def get_analytics_overview(
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
    filters: Annotated[dict[str, datetime | None], Depends(_window_filters)],
) -> AnalyticsOverviewRead:
    data = await AnalyticsService(session).overview(
        tenant_id=auth_context.tenant.id,
        **filters,
    )
    return AnalyticsOverviewRead.model_validate(data)


@router.get(
    "/tickets",
    response_model=TicketMetricsRead,
)
async def get_ticket_metrics(
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
    filters: Annotated[dict[str, datetime | None], Depends(_window_filters)],
) -> TicketMetricsRead:
    service = AnalyticsService(session)
    data = await service.ticket_metrics(
        tenant_id=auth_context.tenant.id,
        **filters,
    )
    start_at, end_at = service._window(
        filters.get("start_at"),
        filters.get("end_at"),
    )
    data.update(
        await TicketTrendService(session).trends(
            tenant_id=auth_context.tenant.id,
            start_at=start_at,
            end_at=end_at,
        )
    )
    return TicketMetricsRead.model_validate(data)


@router.get(
    "/agent-runs",
    response_model=AgentRunMetricsRead,
)
async def get_agent_run_metrics(
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
    filters: Annotated[dict[str, datetime | None], Depends(_window_filters)],
) -> AgentRunMetricsRead:
    data = await AnalyticsService(session).agent_run_metrics(
        tenant_id=auth_context.tenant.id,
        **filters,
    )
    return AgentRunMetricsRead.model_validate(data)


@router.get(
    "/approvals",
    response_model=ApprovalMetricsRead,
)
async def get_approval_metrics(
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
    filters: Annotated[dict[str, datetime | None], Depends(_window_filters)],
) -> ApprovalMetricsRead:
    data = await AnalyticsService(session).approval_metrics(
        tenant_id=auth_context.tenant.id,
        **filters,
    )
    return ApprovalMetricsRead.model_validate(data)


@router.get(
    "/sla",
    response_model=SLAMetricsRead,
)
async def get_sla_metrics(
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
    filters: Annotated[dict[str, datetime | None], Depends(_window_filters)],
) -> SLAMetricsRead:
    data = await AnalyticsService(session).sla_metrics(
        tenant_id=auth_context.tenant.id,
        **filters,
    )
    return SLAMetricsRead.model_validate(data)


@router.get(
    "/queues",
    response_model=QueueMetricsRead,
)
async def get_queue_metrics(
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
) -> QueueMetricsRead:
    data = await WorkforceAnalyticsService(session).queue_metrics(
        tenant_id=auth_context.tenant.id,
    )
    return QueueMetricsRead.model_validate(data)


@router.get(
    "/agents",
    response_model=AgentMetricsRead,
)
async def get_agent_metrics(
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
) -> AgentMetricsRead:
    data = await WorkforceAnalyticsService(session).agent_metrics(
        tenant_id=auth_context.tenant.id,
    )
    return AgentMetricsRead.model_validate(data)


@router.get(
    "/safety",
    response_model=SafetyMetricsRead,
)
async def get_safety_metrics(
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
    filters: Annotated[dict[str, datetime | None], Depends(_window_filters)],
) -> SafetyMetricsRead:
    data = await AnalyticsService(session).safety_metrics(
        tenant_id=auth_context.tenant.id,
        **filters,
    )
    return SafetyMetricsRead.model_validate(data)


@router.get(
    "/memory",
    response_model=MemoryMetricsRead,
)
async def get_memory_metrics(
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
    filters: Annotated[dict[str, datetime | None], Depends(_window_filters)],
) -> MemoryMetricsRead:
    data = await AnalyticsService(session).memory_metrics(
        tenant_id=auth_context.tenant.id,
        **filters,
    )
    return MemoryMetricsRead.model_validate(data)


@router.get(
    "/ai-operations",
    response_model=AIOperationsOverviewRead,
)
async def get_ai_operations_overview(
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
    filters: Annotated[dict[str, datetime | None], Depends(_window_filters)],
) -> AIOperationsOverviewRead:
    return await ActionExecutionService(session).ai_operations(
        tenant_id=auth_context.tenant.id,
        **filters,
    )
