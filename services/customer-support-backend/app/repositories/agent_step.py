import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent_step import (
    AgentStep,
    AgentStepStatus,
)


class AgentStepRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_id(
        self,
        agent_step_id: uuid.UUID,
    ) -> AgentStep | None:
        return await self.session.get(
            AgentStep,
            agent_step_id,
        )

    async def list_by_run(
        self,
        agent_run_id: uuid.UUID,
    ) -> list[AgentStep]:
        statement = (
            select(AgentStep)
            .where(AgentStep.agent_run_id == agent_run_id)
            .order_by(
                AgentStep.sequence_number.asc(),
                AgentStep.created_at.asc(),
            )
        )

        result = await self.session.execute(statement)
        return list(result.scalars().all())

    async def create(
        self,
        *,
        agent_run_id: uuid.UUID,
        step_name: str,
        sequence_number: int,
        status: AgentStepStatus,
        input_json: dict[str, Any],
        output_json: dict[str, Any],
        started_at: datetime | None = None,
        completed_at: datetime | None = None,
        latency_ms: int | None = None,
        model_name: str | None = None,
        prompt_version: str | None = None,
        error_message: str | None = None,
    ) -> AgentStep:
        step = AgentStep(
            agent_run_id=agent_run_id,
            step_name=step_name,
            sequence_number=sequence_number,
            status=status,
            input_json=input_json,
            output_json=output_json,
            started_at=started_at,
            completed_at=completed_at,
            latency_ms=latency_ms,
            model_name=model_name,
            prompt_version=prompt_version,
            error_message=error_message,
        )

        self.session.add(step)
        await self.session.flush()
        await self.session.refresh(step)

        return step
