import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db_session
from app.core.exceptions import ResourceNotFoundError
from app.core.tenant_context import TenantStaffContext, TenantSupervisorContext
from app.models.agent_run import AgentRun
from app.models.tenant import TenantMembershipRole
from app.models.ticket import Ticket
from app.schemas.evaluation import (
    AgentRunEvaluationCreate,
    AgentRunEvaluationRead,
    EvaluationCaseCreate,
    EvaluationCaseRead,
    EvaluationCaseResultRead,
    EvaluationDatasetCreate,
    EvaluationDatasetRead,
    EvaluationExecutionListResponse,
    EvaluationExecutionRead,
)
from app.services.evaluation import EvaluationService
from app.services.evaluation_execution_query import EvaluationExecutionQueryService


router = APIRouter(
    prefix="/evaluations",
    tags=["Evaluations"],
)

DatabaseSession = Annotated[
    AsyncSession,
    Depends(get_db_session),
]


async def _ensure_agent_run_in_tenant(
    *,
    session: AsyncSession,
    agent_run_id: uuid.UUID,
    tenant_id: uuid.UUID,
) -> None:
    result = await session.execute(
        select(AgentRun.id)
        .join(Ticket, AgentRun.ticket_id == Ticket.id)
        .where(
            AgentRun.id == agent_run_id,
            Ticket.tenant_id == tenant_id,
        )
    )
    if result.scalar_one_or_none() is None:
        raise ResourceNotFoundError("Agent run not found.")


@router.post(
    "/agent-runs/{agent_run_id}",
    response_model=AgentRunEvaluationRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_agent_run_evaluation(
    agent_run_id: uuid.UUID,
    payload: AgentRunEvaluationCreate,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> AgentRunEvaluationRead:
    if payload.is_final and auth_context.role not in {
        TenantMembershipRole.SUPERVISOR,
        TenantMembershipRole.ADMINISTRATOR,
    }:
        from app.core.authorization import authorization_exception

        raise authorization_exception(
            "Final evaluations require supervisor access."
        )
    await _ensure_agent_run_in_tenant(
        session=session,
        agent_run_id=agent_run_id,
        tenant_id=auth_context.tenant.id,
    )
    evaluation = await EvaluationService(session).create_human_evaluation(
        agent_run_id=agent_run_id,
        reviewer_user_id=auth_context.user.id,
        payload=payload,
    )
    return AgentRunEvaluationRead.model_validate(evaluation)


@router.get(
    "/agent-runs/{agent_run_id}",
    response_model=AgentRunEvaluationRead | None,
)
async def get_agent_run_evaluation(
    agent_run_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> AgentRunEvaluationRead | None:
    await _ensure_agent_run_in_tenant(
        session=session,
        agent_run_id=agent_run_id,
        tenant_id=auth_context.tenant.id,
    )
    evaluation = await EvaluationService(session).get_run_evaluation(agent_run_id)
    if evaluation is None:
        return None
    return AgentRunEvaluationRead.model_validate(evaluation)


@router.get(
    "/agent-runs/{agent_run_id}/current",
    response_model=AgentRunEvaluationRead | None,
)
async def get_current_agent_run_evaluation_alias(
    agent_run_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> AgentRunEvaluationRead | None:
    return await get_agent_run_evaluation(agent_run_id, session, auth_context)


@router.get(
    "/agent-runs/{agent_run_id}/history",
    response_model=list[AgentRunEvaluationRead],
)
async def list_agent_run_evaluation_history(
    agent_run_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> list[AgentRunEvaluationRead]:
    await _ensure_agent_run_in_tenant(
        session=session,
        agent_run_id=agent_run_id,
        tenant_id=auth_context.tenant.id,
    )
    evaluations = await EvaluationService(session).list_run_evaluations(agent_run_id)
    return [AgentRunEvaluationRead.model_validate(item) for item in evaluations]


@router.post(
    "/datasets",
    response_model=EvaluationDatasetRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_evaluation_dataset(
    payload: EvaluationDatasetCreate,
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
) -> EvaluationDatasetRead:
    dataset = await EvaluationService(session).create_dataset(
        tenant_id=auth_context.tenant.id,
        created_by_user_id=auth_context.user.id,
        payload=payload,
    )
    return EvaluationDatasetRead.model_validate(dataset)


@router.get(
    "/datasets",
    response_model=list[EvaluationDatasetRead],
)
async def list_evaluation_datasets(
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
) -> list[EvaluationDatasetRead]:
    datasets = await EvaluationService(session).list_datasets(
        tenant_id=auth_context.tenant.id,
    )
    return [EvaluationDatasetRead.model_validate(item) for item in datasets]


@router.get(
    "/datasets/{dataset_id}",
    response_model=EvaluationDatasetRead,
)
async def get_evaluation_dataset(
    dataset_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
) -> EvaluationDatasetRead:
    dataset = await EvaluationService(session).get_dataset(
        dataset_id,
        tenant_id=auth_context.tenant.id,
    )
    return EvaluationDatasetRead.model_validate(dataset)


@router.post(
    "/datasets/{dataset_id}/cases",
    response_model=EvaluationCaseRead,
    status_code=status.HTTP_201_CREATED,
)
async def add_evaluation_case(
    dataset_id: uuid.UUID,
    payload: EvaluationCaseCreate,
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
) -> EvaluationCaseRead:
    case = await EvaluationService(session).add_case(
        dataset_id=dataset_id,
        tenant_id=auth_context.tenant.id,
        payload=payload,
    )
    return EvaluationCaseRead.model_validate(case)


@router.post(
    "/datasets/{dataset_id}/activate",
    response_model=EvaluationDatasetRead,
)
async def activate_evaluation_dataset(
    dataset_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
) -> EvaluationDatasetRead:
    dataset = await EvaluationService(session).activate_dataset(
        dataset_id,
        tenant_id=auth_context.tenant.id,
    )
    return EvaluationDatasetRead.model_validate(dataset)


@router.post(
    "/datasets/{dataset_id}/executions",
    response_model=EvaluationExecutionRead,
    status_code=status.HTTP_201_CREATED,
)
async def execute_evaluation_dataset_alias(
    dataset_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
) -> EvaluationExecutionRead:
    return await execute_evaluation_dataset(dataset_id, session, auth_context)


@router.post(
    "/datasets/{dataset_id}/execute",
    response_model=EvaluationExecutionRead,
    status_code=status.HTTP_201_CREATED,
)
async def execute_evaluation_dataset(
    dataset_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
) -> EvaluationExecutionRead:
    execution = await EvaluationService(session).execute_dataset(
        dataset_id=dataset_id,
        tenant_id=auth_context.tenant.id,
        triggered_by_user_id=auth_context.user.id,
    )
    return EvaluationExecutionRead.model_validate(execution)


@router.get(
    "/executions",
    response_model=EvaluationExecutionListResponse,
)
async def list_evaluation_executions(
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    search: str | None = Query(default=None, min_length=1, max_length=100),
    status: Literal["pending", "running", "completed", "failed", "cancelled"] | None = None,
    dataset_id: uuid.UUID | None = None,
    dataset_status: Literal["draft", "active", "archived"] | None = None,
    triggered_by_user_id: uuid.UUID | None = None,
    created_from: datetime | None = None,
    created_to: datetime | None = None,
    started_from: datetime | None = None,
    started_to: datetime | None = None,
    completed_from: datetime | None = None,
    completed_to: datetime | None = None,
    has_errors: bool | None = None,
    min_pass_rate: float | None = Query(default=None, ge=0, le=1),
    max_pass_rate: float | None = Query(default=None, ge=0, le=1),
    sort_by: Literal[
        "created_at",
        "started_at",
        "completed_at",
        "status",
        "total_cases",
        "passed_cases",
        "failed_cases",
        "error_cases",
        "pass_rate",
    ] = "created_at",
    sort_order: Literal["asc", "desc"] = "desc",
) -> EvaluationExecutionListResponse:
    return await EvaluationExecutionQueryService(session).list_executions(
        tenant_id=auth_context.tenant.id,
        page=page,
        page_size=page_size,
        search=search,
        status=status,
        dataset_id=dataset_id,
        dataset_status=dataset_status,
        triggered_by_user_id=triggered_by_user_id,
        created_from=created_from,
        created_to=created_to,
        started_from=started_from,
        started_to=started_to,
        completed_from=completed_from,
        completed_to=completed_to,
        has_errors=has_errors,
        min_pass_rate=min_pass_rate,
        max_pass_rate=max_pass_rate,
        sort_by=sort_by,
        sort_order=sort_order,
    )


@router.get(
    "/executions/{execution_id}",
    response_model=EvaluationExecutionRead,
)
async def get_evaluation_execution(
    execution_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
) -> EvaluationExecutionRead:
    execution = await EvaluationService(session).get_execution(
        execution_id,
        tenant_id=auth_context.tenant.id,
    )
    return EvaluationExecutionRead.model_validate(execution)


@router.get(
    "/executions/{execution_id}/results",
    response_model=list[EvaluationCaseResultRead],
)
async def list_evaluation_execution_results(
    execution_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
    limit: Annotated[int, Query(ge=1)] = settings.evaluation_default_page_size,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[EvaluationCaseResultRead]:
    results = await EvaluationService(session).list_execution_results(
        execution_id,
        tenant_id=auth_context.tenant.id,
        limit=limit,
        offset=offset,
    )
    return [EvaluationCaseResultRead.model_validate(item) for item in results]
