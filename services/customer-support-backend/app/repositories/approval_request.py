import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent_run import AgentRun
from app.models.approval_request import (
    ApprovalRequest,
    ApprovalStatus,
)
from app.models.ticket import Ticket


class ApprovalRequestRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_id(
        self,
        approval_request_id: uuid.UUID,
    ) -> ApprovalRequest | None:
        statement = (
            select(ApprovalRequest)
            .where(ApprovalRequest.id == approval_request_id)
            .execution_options(populate_existing=True)
        )

        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def get_by_id_for_tenant(
        self,
        approval_request_id: uuid.UUID,
        tenant_id: uuid.UUID,
    ) -> ApprovalRequest | None:
        statement = (
            select(ApprovalRequest)
            .join(AgentRun, AgentRun.id == ApprovalRequest.agent_run_id)
            .join(Ticket, Ticket.id == AgentRun.ticket_id)
            .where(
                ApprovalRequest.id == approval_request_id,
                Ticket.tenant_id == tenant_id,
            )
            .execution_options(populate_existing=True)
        )

        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def get_by_id_for_update(
        self,
        approval_request_id: uuid.UUID,
    ) -> ApprovalRequest | None:
        statement = (
            select(ApprovalRequest)
            .where(
                ApprovalRequest.id == approval_request_id,
            )
            .with_for_update()
        )

        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def get_by_id_for_tenant_for_update(
        self,
        approval_request_id: uuid.UUID,
        tenant_id: uuid.UUID,
    ) -> ApprovalRequest | None:
        statement = (
            select(ApprovalRequest)
            .join(AgentRun, AgentRun.id == ApprovalRequest.agent_run_id)
            .join(Ticket, Ticket.id == AgentRun.ticket_id)
            .where(
                ApprovalRequest.id == approval_request_id,
                Ticket.tenant_id == tenant_id,
            )
            .with_for_update(of=ApprovalRequest)
        )

        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def list_by_run(
        self,
        agent_run_id: uuid.UUID,
    ) -> list[ApprovalRequest]:
        statement = (
            select(ApprovalRequest)
            .where(
                ApprovalRequest.agent_run_id == agent_run_id,
            )
            .order_by(ApprovalRequest.created_at.asc())
        )

        result = await self.session.execute(statement)
        return list(result.scalars().all())

    async def list_by_run_for_tenant(
        self,
        agent_run_id: uuid.UUID,
        tenant_id: uuid.UUID,
    ) -> list[ApprovalRequest]:
        statement = (
            select(ApprovalRequest)
            .join(AgentRun, AgentRun.id == ApprovalRequest.agent_run_id)
            .join(Ticket, Ticket.id == AgentRun.ticket_id)
            .where(
                ApprovalRequest.agent_run_id == agent_run_id,
                Ticket.tenant_id == tenant_id,
            )
            .order_by(ApprovalRequest.created_at.asc())
        )

        result = await self.session.execute(statement)
        return list(result.scalars().all())

    async def create(
        self,
        *,
        agent_run_id: uuid.UUID,
        requested_by_id: uuid.UUID | None,
        reason: str,
        draft_content: str,
        approval_metadata: dict[str, Any],
        expires_at: datetime | None = None,
    ) -> ApprovalRequest:
        request = ApprovalRequest(
            agent_run_id=agent_run_id,
            requested_by_id=requested_by_id,
            status=ApprovalStatus.PENDING,
            reason=reason,
            draft_content=draft_content,
            approval_metadata=approval_metadata,
            expires_at=expires_at,
        )

        self.session.add(request)
        await self.session.flush()
        await self.session.refresh(request)

        return request

    async def review(
        self,
        approval: ApprovalRequest,
        *,
        status: ApprovalStatus,
        reviewed_by_id: uuid.UUID,
        reviewer_notes: str | None,
        reviewed_at: datetime,
    ) -> ApprovalRequest:
        approval.status = status
        approval.reviewed_by_id = reviewed_by_id
        approval.reviewer_notes = reviewer_notes
        approval.reviewed_at = reviewed_at

        await self.session.flush()
        await self.session.refresh(approval)

        return approval
