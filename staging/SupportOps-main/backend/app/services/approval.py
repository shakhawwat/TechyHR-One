import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    BusinessRuleError,
    ResourceConflictError,
    ResourceNotFoundError,
)
from app.models.agent_run import AgentRun, AgentRunStatus
from app.models.agent_step import AgentStepStatus
from app.models.approval_request import (
    ApprovalRequest,
    ApprovalStatus,
)
from app.models.message import Message
from app.models.ticket import TicketStatus
from app.repositories.agent_run import AgentRunRepository
from app.repositories.agent_step import AgentStepRepository
from app.repositories.approval_request import (
    ApprovalRequestRepository,
)
from app.repositories.conversation import ConversationRepository
from app.repositories.message import MessageRepository
from app.repositories.ticket import TicketRepository
from app.services.action_execution import ActionExecutionService
from app.services.ticket_lifecycle import TicketLifecycleService


@dataclass
class ApprovalDecisionResult:
    approval: ApprovalRequest
    agent_run: AgentRun
    message: Message | None


class ApprovalService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.approval_repository = ApprovalRequestRepository(
            session,
        )
        self.run_repository = AgentRunRepository(session)
        self.step_repository = AgentStepRepository(session)
        self.ticket_repository = TicketRepository(session)
        self.conversation_repository = ConversationRepository(
            session,
        )
        self.message_repository = MessageRepository(session)

    @staticmethod
    def validate_pending_approval(
        approval: ApprovalRequest,
    ) -> None:
        if approval.status != ApprovalStatus.PENDING:
            raise BusinessRuleError(
                "This approval request has already been reviewed.",
            )

        now = datetime.now(timezone.utc)

        if (
            approval.expires_at is not None
            and approval.expires_at <= now
        ):
            raise BusinessRuleError(
                "This approval request has expired.",
            )

    async def get_context(
        self,
        approval_request_id: uuid.UUID,
        tenant_id: uuid.UUID | None = None,
    ) -> tuple[ApprovalRequest, AgentRun]:
        approval = (
            await self.approval_repository.get_by_id_for_tenant_for_update(
                approval_request_id,
                tenant_id,
            )
            if tenant_id is not None
            else await self.approval_repository.get_by_id_for_update(
                approval_request_id,
            )
        )

        if approval is None:
            raise ResourceNotFoundError(
                "Approval request not found.",
            )

        self.validate_pending_approval(approval)

        agent_run = (
            await self.run_repository.get_by_id_for_tenant(
                approval.agent_run_id,
                tenant_id,
            )
            if tenant_id is not None
            else await self.run_repository.get_by_id(
                approval.agent_run_id,
            )
        )

        if agent_run is None:
            raise ResourceNotFoundError("Agent run not found.")

        if (
            agent_run.status
            != AgentRunStatus.WAITING_FOR_APPROVAL
        ):
            raise BusinessRuleError(
                "The related agent run is not waiting for approval.",
            )

        return approval, agent_run

    async def next_step_number(
        self,
        agent_run_id: uuid.UUID,
    ) -> int:
        steps = await self.step_repository.list_by_run(
            agent_run_id,
        )

        if not steps:
            return 1

        return max(
            step.sequence_number for step in steps
        ) + 1

    async def approve(
        self,
        *,
        approval_request_id: uuid.UUID,
        reviewer_id: uuid.UUID,
        reviewer_notes: str | None,
        tenant_id: uuid.UUID | None = None,
    ) -> ApprovalDecisionResult:
        approval, agent_run = await self.get_context(
            approval_request_id,
            tenant_id=tenant_id,
        )

        conversation = (
            await self.conversation_repository.get_by_id(
                agent_run.conversation_id,
            )
        )

        if conversation is None:
            raise ResourceNotFoundError(
                "Conversation not found.",
            )

        ticket = (
            await self.ticket_repository.get_by_id_for_tenant(
                ticket_id=agent_run.ticket_id,
                tenant_id=tenant_id,
            )
            if tenant_id is not None
            else await self.ticket_repository.get_by_id(
                agent_run.ticket_id,
            )
        )

        if ticket is None:
            raise ResourceNotFoundError("Ticket not found.")

        reviewed_at = datetime.now(timezone.utc)
        approval_id = approval.id
        agent_run_id = agent_run.id

        try:

            await self.approval_repository.review(
                approval,
                status=ApprovalStatus.APPROVED,
                reviewed_by_id=reviewer_id,
                reviewer_notes=reviewer_notes,
                reviewed_at=reviewed_at,
            )

            await self.run_repository.update(
                agent_run,
                status=AgentRunStatus.COMPLETED,
                completed_at=reviewed_at,
                error_message=None,
            )

            step_number = await self.next_step_number(agent_run_id)

            await self.step_repository.create(
                agent_run_id=agent_run_id,
                step_name="approval_completed",
                sequence_number=step_number,
                status=AgentStepStatus.COMPLETED,
                input_json={
                    "approval_request_id": str(approval_id),
                    "reviewer_id": str(reviewer_id),
                    "reviewer_notes": reviewer_notes,
                },
                output_json={
                    "approval_status": ApprovalStatus.APPROVED.value,
                    "agent_run_status": AgentRunStatus.COMPLETED.value,
                },
                started_at=reviewed_at,
                completed_at=reviewed_at,
                latency_ms=0,
                model_name=None,
                prompt_version=None,
            )

            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise

        if tenant_id is not None:
            await ActionExecutionService(self.session).resume_for_approval(
                approval_request_id=approval_id,
                tenant_id=tenant_id,
                resumed_by_id=reviewer_id,
            )

        refreshed_approval = (
            await self.approval_repository.get_by_id_for_tenant(
                approval_id,
                tenant_id,
            )
            if tenant_id is not None
            else await self.approval_repository.get_by_id(
                approval_id,
            )
        )
        refreshed_run = (
            await self.run_repository.get_by_id_for_tenant(
                agent_run_id,
                tenant_id,
            )
            if tenant_id is not None
            else await self.run_repository.get_by_id(
                agent_run_id,
            )
        )
        if refreshed_approval is None:
            raise ResourceNotFoundError(
                "Approval request not found.",
            )

        if refreshed_run is None:
            raise ResourceNotFoundError("Agent run not found.")

        return ApprovalDecisionResult(
            approval=refreshed_approval,
            agent_run=refreshed_run,
            message=None,
        )

    async def reject(
        self,
        *,
        approval_request_id: uuid.UUID,
        reviewer_id: uuid.UUID,
        reviewer_notes: str | None,
        tenant_id: uuid.UUID | None = None,
    ) -> ApprovalDecisionResult:
        approval, agent_run = await self.get_context(
            approval_request_id,
            tenant_id=tenant_id,
        )

        ticket = (
            await self.ticket_repository.get_by_id_for_tenant(
                ticket_id=agent_run.ticket_id,
                tenant_id=tenant_id,
            )
            if tenant_id is not None
            else await self.ticket_repository.get_by_id(
                agent_run.ticket_id,
            )
        )

        if ticket is None:
            raise ResourceNotFoundError("Ticket not found.")

        reviewed_at = datetime.now(timezone.utc)
        approval_id = approval.id
        agent_run_id = agent_run.id
        ticket_id = agent_run.ticket_id

        try:
            await self.approval_repository.review(
                approval,
                status=ApprovalStatus.REJECTED,
                reviewed_by_id=reviewer_id,
                reviewer_notes=reviewer_notes,
                reviewed_at=reviewed_at,
            )

            await self.run_repository.update(
                agent_run,
                status=AgentRunStatus.CANCELLED,
                completed_at=reviewed_at,
                error_message=None,
            )

            step_number = await self.next_step_number(agent_run_id)

            await self.step_repository.create(
                agent_run_id=agent_run_id,
                step_name="approval_rejected",
                sequence_number=step_number,
                status=AgentStepStatus.COMPLETED,
                input_json={
                    "approval_request_id": str(approval_id),
                    "reviewer_id": str(reviewer_id),
                    "reviewer_notes": reviewer_notes,
                },
                output_json={
                    "approval_status": ApprovalStatus.REJECTED.value,
                    "message_created": False,
                    "ticket_status": TicketStatus.IN_PROGRESS.value,
                    "agent_run_status": AgentRunStatus.CANCELLED.value,
                },
                started_at=reviewed_at,
                completed_at=reviewed_at,
                latency_ms=0,
                model_name=None,
                prompt_version=None,
            )

            try:
                await TicketLifecycleService(
                    self.session
                ).handle_approval_reviewed(
                    ticket_id=ticket_id,
                    actor_user_id=reviewer_id,
                    commit=False,
                )
            except (BusinessRuleError, ResourceConflictError):
                # Approval review is authoritative for the AI action even when
                # the surrounding ticket was not in an approval-specific state.
                pass
            if tenant_id is not None:
                await ActionExecutionService(
                    self.session,
                ).mark_approval_rejected(
                    approval_request_id=approval_id,
                    tenant_id=tenant_id,
                )

            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise

        refreshed_approval = (
            await self.approval_repository.get_by_id_for_tenant(
                approval_id,
                tenant_id,
            )
            if tenant_id is not None
            else await self.approval_repository.get_by_id(
                approval_id,
            )
        )
        refreshed_run = (
            await self.run_repository.get_by_id_for_tenant(
                agent_run_id,
                tenant_id,
            )
            if tenant_id is not None
            else await self.run_repository.get_by_id(
                agent_run_id,
            )
        )

        if refreshed_approval is None:
            raise ResourceNotFoundError(
                "Approval request not found.",
            )

        if refreshed_run is None:
            raise ResourceNotFoundError("Agent run not found.")

        return ApprovalDecisionResult(
            approval=refreshed_approval,
            agent_run=refreshed_run,
            message=None,
        )
