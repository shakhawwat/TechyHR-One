import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.agent_run import (
    AgentRiskLevel,
    AgentRun,
    AgentRunStatus,
)
from app.models.ticket import Ticket


class AgentRunRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_id(
        self,
        agent_run_id: uuid.UUID,
    ) -> AgentRun | None:
        statement = (
            select(AgentRun)
            .options(
                selectinload(AgentRun.steps),
                selectinload(AgentRun.approval_requests),
            )
            .where(AgentRun.id == agent_run_id)
            .execution_options(populate_existing=True)
        )

        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def get_by_id_for_tenant(
        self,
        agent_run_id: uuid.UUID,
        tenant_id: uuid.UUID,
    ) -> AgentRun | None:
        statement = (
            select(AgentRun)
            .join(Ticket, Ticket.id == AgentRun.ticket_id)
            .options(
                selectinload(AgentRun.steps),
                selectinload(AgentRun.approval_requests),
            )
            .where(
                AgentRun.id == agent_run_id,
                Ticket.tenant_id == tenant_id,
            )
            .execution_options(populate_existing=True)
        )

        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def list_by_ticket(
        self,
        ticket_id: uuid.UUID,
    ) -> list[AgentRun]:
        statement = (
            select(AgentRun)
            .options(
                selectinload(AgentRun.steps),
                selectinload(AgentRun.approval_requests),
            )
            .where(AgentRun.ticket_id == ticket_id)
            .order_by(AgentRun.created_at.desc())
            .execution_options(populate_existing=True)
        )

        result = await self.session.execute(statement)
        return list(result.scalars().unique().all())

    async def list_by_ticket_for_tenant(
        self,
        ticket_id: uuid.UUID,
        tenant_id: uuid.UUID,
    ) -> list[AgentRun]:
        statement = (
            select(AgentRun)
            .join(Ticket, Ticket.id == AgentRun.ticket_id)
            .options(
                selectinload(AgentRun.steps),
                selectinload(AgentRun.approval_requests),
            )
            .where(
                AgentRun.ticket_id == ticket_id,
                Ticket.tenant_id == tenant_id,
            )
            .order_by(AgentRun.created_at.desc())
            .execution_options(populate_existing=True)
        )

        result = await self.session.execute(statement)
        return list(result.scalars().unique().all())

    async def create(
        self,
        *,
        ticket_id: uuid.UUID,
        conversation_id: uuid.UUID,
        triggering_message_id: uuid.UUID,
        workflow_name: str,
        workflow_version: str,
        state_json: dict[str, Any],
    ) -> AgentRun:
        agent_run = AgentRun(
            ticket_id=ticket_id,
            conversation_id=conversation_id,
            triggering_message_id=triggering_message_id,
            status=AgentRunStatus.PENDING,
            workflow_name=workflow_name,
            workflow_version=workflow_version,
            state_json=state_json,
        )

        self.session.add(agent_run)
        await self.session.flush()
        await self.session.refresh(agent_run)

        return agent_run

    async def update(
        self,
        agent_run: AgentRun,
        *,
        status: AgentRunStatus | None = None,
        intent: str | None = None,
        risk_level: AgentRiskLevel | None = None,
        confidence: Decimal | None = None,
        draft_response: str | None = None,
        requires_approval: bool | None = None,
        state_json: dict[str, Any] | None = None,
        started_at: datetime | None = None,
        completed_at: datetime | None = None,
        failed_at: datetime | None = None,
        error_message: str | None = None,
    ) -> AgentRun:
        if status is not None:
            agent_run.status = status

        if intent is not None:
            agent_run.intent = intent

        if risk_level is not None:
            agent_run.risk_level = risk_level

        if confidence is not None:
            agent_run.confidence = confidence

        if draft_response is not None:
            agent_run.draft_response = draft_response

        if requires_approval is not None:
            agent_run.requires_approval = requires_approval

        if state_json is not None:
            agent_run.state_json = state_json

        if started_at is not None:
            agent_run.started_at = started_at

        if completed_at is not None:
            agent_run.completed_at = completed_at

        if failed_at is not None:
            agent_run.failed_at = failed_at

        agent_run.error_message = error_message

        await self.session.flush()
        return agent_run
