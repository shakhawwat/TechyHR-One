from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.simulation_run import SimulationRun
from app.schemas.simulation import SimulationReadinessRead


class SimulationReadinessService:
    def __init__(
        self,
        session: AsyncSession,
    ) -> None:
        self.session = session

    async def get_readiness(
        self,
        *,
        tenant_id: uuid.UUID,
    ) -> SimulationReadinessRead:
        completed_result = await self.session.execute(
            select(func.count(SimulationRun.id)).where(
                SimulationRun.tenant_id == tenant_id,
                SimulationRun.status.in_(("passed", "failed")),
            )
        )
        successful_result = await self.session.execute(
            select(
                func.count(SimulationRun.id),
                func.max(SimulationRun.completed_at),
            ).where(
                SimulationRun.tenant_id == tenant_id,
                SimulationRun.status == "passed",
                SimulationRun.completed_at.is_not(None),
            )
        )
        successful_runs, latest_success_at = successful_result.one()
        ready = int(successful_runs) > 0

        return SimulationReadinessRead(
            ready=ready,
            completed_runs=int(
                completed_result.scalar_one()
            ),
            successful_runs=int(successful_runs),
            latest_success_at=latest_success_at,
            reason=None
            if ready
            else "no_successful_simulation",
        )
