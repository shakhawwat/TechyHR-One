import os
import uuid
from typing import Annotated, Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ResourceNotFoundError
from app.core.database import get_db_session
from app.core.tenant_context import TenantAdministratorContext, TenantSupervisorContext
from app.models.simulation_run import SimulationRun, SimulationScenarioRun
from app.schemas.simulation import (
    SimulationCreate,
    SimulationRead,
    SimulationReadinessRead,
)
from app.services.simulation_readiness import SimulationReadinessService
from app.simulation.runner import SimulationRunner
from app.services.simulation_report import SimulationReportService

router = APIRouter(
    prefix="/simulations",
    tags=["Simulations"],
)

DatabaseSession = Annotated[
    AsyncSession,
    Depends(get_db_session),
]


def ensure_simulation_mode() -> None:
    if os.environ.get("SIMULATION_MODE") != "true":
        raise HTTPException(
            status_code=404,
            detail="Simulation endpoints are disabled when SIMULATION_MODE is not true.",
        )


async def get_simulation_run_for_tenant(
    *,
    session: AsyncSession,
    simulation_run_id: uuid.UUID,
    tenant_id: uuid.UUID,
) -> SimulationRun:
    stmt = select(SimulationRun).where(
        SimulationRun.id == simulation_run_id,
        SimulationRun.tenant_id == tenant_id,
    )
    res = await session.execute(stmt)
    run = res.scalar_one_or_none()
    if not run:
        raise ResourceNotFoundError("Simulation run not found.")
    return run


@router.post(
    "",
    response_model=SimulationRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_simulation(
    payload: SimulationCreate,
    session: DatabaseSession,
    auth_context: TenantAdministratorContext,
) -> SimulationRead:
    ensure_simulation_mode()

    run = SimulationRun(
        name=payload.name,
        tenant_id=auth_context.tenant.id,
        seed=payload.seed,
        status="pending",
        scenario_count=0,
        configuration=payload.configuration or {},
        summary={},
        created_by_user_id=auth_context.user.id,
    )
    session.add(run)
    await session.commit()
    await session.refresh(run)
    return SimulationRead.model_validate(run)


@router.get(
    "",
    response_model=List[SimulationRead],
)
async def list_simulations(
    session: DatabaseSession,
    _: TenantSupervisorContext,
) -> List[SimulationRead]:
    ensure_simulation_mode()

    stmt = (
        select(SimulationRun)
        .where(SimulationRun.tenant_id == _.tenant.id)
        .order_by(SimulationRun.created_at.desc())
    )
    res = await session.execute(stmt)
    runs = res.scalars().all()
    return [SimulationRead.model_validate(r) for r in runs]


@router.get(
    "/readiness",
    response_model=SimulationReadinessRead,
)
async def get_simulation_readiness(
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
) -> SimulationReadinessRead:
    return await SimulationReadinessService(
        session,
    ).get_readiness(
        tenant_id=auth_context.tenant.id,
    )


@router.get(
    "/{simulation_run_id}",
    response_model=SimulationRead,
)
async def get_simulation(
    simulation_run_id: uuid.UUID,
    session: DatabaseSession,
    _: TenantSupervisorContext,
) -> SimulationRead:
    ensure_simulation_mode()

    run = await get_simulation_run_for_tenant(
        session=session,
        simulation_run_id=simulation_run_id,
        tenant_id=_.tenant.id,
    )
    return SimulationRead.model_validate(run)


@router.post(
    "/{simulation_run_id}/execute",
    response_model=SimulationRead,
)
async def execute_simulation(
    simulation_run_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantAdministratorContext,
) -> SimulationRead:
    ensure_simulation_mode()

    run = await get_simulation_run_for_tenant(
        session=session,
        simulation_run_id=simulation_run_id,
        tenant_id=auth_context.tenant.id,
    )

    if run.status == "running":
        raise HTTPException(
            status_code=400,
            detail="Simulation is already running.",
        )

    # Execute simulation runner synchronously
    runner = SimulationRunner(session)
    config = run.configuration or {}

    await runner.execute_run(
        name=run.name,
        seed=run.seed,
        config=config,
        created_by_user_id=auth_context.user.id,
        tenant_id=auth_context.tenant.id,
    )

    # Reload and generate report
    await session.refresh(run)
    report_service = SimulationReportService(session)
    await report_service.generate_report(
        run.id,
        tenant_id=auth_context.tenant.id,
    )
    await session.refresh(run)

    return SimulationRead.model_validate(run)


@router.post(
    "/{simulation_run_id}/cancel",
    response_model=SimulationRead,
)
async def cancel_simulation(
    simulation_run_id: uuid.UUID,
    session: DatabaseSession,
    _: TenantAdministratorContext,
) -> SimulationRead:
    ensure_simulation_mode()

    run = await get_simulation_run_for_tenant(
        session=session,
        simulation_run_id=simulation_run_id,
        tenant_id=_.tenant.id,
    )

    run.status = "cancelled"
    await session.commit()
    await session.refresh(run)
    return SimulationRead.model_validate(run)


@router.get(
    "/{simulation_run_id}/scenarios",
    response_model=List[Dict[str, Any]],
)
async def list_simulation_scenarios(
    simulation_run_id: uuid.UUID,
    session: DatabaseSession,
    _: TenantSupervisorContext,
) -> List[Dict[str, Any]]:
    ensure_simulation_mode()

    await get_simulation_run_for_tenant(
        session=session,
        simulation_run_id=simulation_run_id,
        tenant_id=_.tenant.id,
    )
    stmt = select(SimulationScenarioRun).where(
        SimulationScenarioRun.simulation_run_id == simulation_run_id
    )
    res = await session.execute(stmt)
    scenarios = res.scalars().all()
    return [
        {
            "id": str(s.id),
            "scenario_key": s.scenario_key,
            "status": s.status,
            "ticket_id": str(s.ticket_id) if s.ticket_id else None,
            "customer_id": str(s.customer_id) if s.customer_id else None,
            "agent_run_id": str(s.agent_run_id) if s.agent_run_id else None,
            "approval_id": str(s.approval_id) if s.approval_id else None,
            "response_draft_id": str(s.response_draft_id) if s.response_draft_id else None,
            "message_id": str(s.message_id) if s.message_id else None,
            "started_at": s.started_at.isoformat() if s.started_at else None,
            "completed_at": s.completed_at.isoformat() if s.completed_at else None,
            "error_code": s.error_code,
            "error_message": s.error_message,
            "metrics": s.metrics,
        }
        for s in scenarios
    ]


@router.get(
    "/{simulation_run_id}/report",
    response_model=Dict[str, Any],
)
async def get_simulation_report(
    simulation_run_id: uuid.UUID,
    session: DatabaseSession,
    _: TenantSupervisorContext,
) -> Dict[str, Any]:
    ensure_simulation_mode()

    report_service = SimulationReportService(session)
    return await report_service.generate_report(
        simulation_run_id,
        tenant_id=_.tenant.id,
    )
