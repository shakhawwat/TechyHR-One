import uuid
from datetime import datetime, timezone

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    BusinessRuleError,
    ResourceConflictError,
    ResourceNotFoundError,
)
from app.models.agent_run import AgentRun
from app.models.agent_step import (
    AgentStep,
    AgentStepStatus,
)
from app.models.approval_request import ApprovalRequest
from app.repositories.agent_run import AgentRunRepository
from app.repositories.agent_step import AgentStepRepository
from app.repositories.approval_request import (
    ApprovalRequestRepository,
)
from app.repositories.conversation import ConversationRepository
from app.repositories.message import MessageRepository
from app.repositories.ticket import TicketRepository
from app.schemas.agent import (
    AgentProcessRequest,
    CancellationApprovalReviewRead,
    CancellationEligibilityRead,
    CancellationEvidenceSnapshotRead,
    CancellationPolicySourceRead,
    EscalationApprovalReviewRead,
    EscalationRoutingRead,
    RefundApprovalReviewRead,
    PaymentIssueApprovalReviewRead,
    PaymentIssueAnalysisRead,
    PaymentIssueEvidenceSnapshotRead,
    PaymentIssuePolicySourceRead,
    ReturnReplacementApprovalReviewRead,
    ReturnReplacementEligibilityRead,
    ReturnReplacementEvidenceSnapshotRead,
    ReturnReplacementPolicySourceRead,
)


class AgentRunService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.run_repository = AgentRunRepository(session)
        self.step_repository = AgentStepRepository(session)
        self.approval_repository = ApprovalRequestRepository(
            session,
        )
        self.ticket_repository = TicketRepository(session)
        self.conversation_repository = ConversationRepository(
            session,
        )
        self.message_repository = MessageRepository(session)

    async def create_run(
        self,
        *,
        ticket_id: uuid.UUID,
        payload: AgentProcessRequest,
        tenant_id: uuid.UUID | None = None,
    ) -> AgentRun:
        ticket = (
            await self.ticket_repository.get_by_id_for_tenant(
                ticket_id=ticket_id,
                tenant_id=tenant_id,
            )
            if tenant_id is not None
            else await self.ticket_repository.get_by_id(ticket_id)
        )

        if ticket is None:
            raise ResourceNotFoundError("Ticket not found.")

        conversation = await self.conversation_repository.get_by_id(
            payload.conversation_id,
        )

        if conversation is None:
            raise ResourceNotFoundError("Conversation not found.")

        if conversation.ticket_id != ticket.id:
            raise BusinessRuleError(
                "Conversation does not belong to the specified ticket.",
            )

        message = await self.message_repository.get_by_id(
            payload.triggering_message_id,
        )

        if message is None:
            raise ResourceNotFoundError(
                "Triggering message not found.",
            )

        if message.conversation_id != conversation.id:
            raise BusinessRuleError(
                "Triggering message does not belong to the "
                "specified conversation.",
            )

        initial_state = {
            "ticket_id": str(ticket.id),
            "conversation_id": str(conversation.id),
            "triggering_message_id": str(message.id),
            "ticket_number": ticket.ticket_number,
            "ticket_subject": ticket.subject,
            "ticket_category": ticket.category.value,
            "ticket_priority": ticket.priority.value,
            "triggering_message": message.content,
            "workflow_name": payload.workflow_name,
            "workflow_version": payload.workflow_version,
        }

        started_at = datetime.now(timezone.utc)

        agent_run = await self.run_repository.create(
            ticket_id=ticket.id,
            conversation_id=conversation.id,
            triggering_message_id=message.id,
            workflow_name=payload.workflow_name,
            workflow_version=payload.workflow_version,
            state_json=initial_state,
        )

        await self.step_repository.create(
            agent_run_id=agent_run.id,
            step_name="initialize_run",
            sequence_number=1,
            status=AgentStepStatus.COMPLETED,
            input_json={
                "ticket_id": str(ticket.id),
                "conversation_id": str(conversation.id),
                "triggering_message_id": str(message.id),
            },
            output_json={
                "state_initialized": True,
                "workflow_name": payload.workflow_name,
                "workflow_version": payload.workflow_version,
            },
            started_at=started_at,
            completed_at=started_at,
            latency_ms=0,
            model_name=None,
            prompt_version=None,
        )

        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()

            raise ResourceConflictError(
                "Agent run conflicts with existing data.",
            ) from exc

        created_run = await self.run_repository.get_by_id(
            agent_run.id,
        )

        if created_run is None:
            raise ResourceNotFoundError("Agent run not found.")

        return created_run

    async def get_run(
        self,
        agent_run_id: uuid.UUID,
        tenant_id: uuid.UUID | None = None,
    ) -> AgentRun:
        agent_run = (
            await self.run_repository.get_by_id_for_tenant(
                agent_run_id,
                tenant_id,
            )
            if tenant_id is not None
            else await self.run_repository.get_by_id(
                agent_run_id,
            )
        )

        if agent_run is None:
            raise ResourceNotFoundError("Agent run not found.")

        return agent_run

    async def list_steps(
        self,
        agent_run_id: uuid.UUID,
        tenant_id: uuid.UUID | None = None,
    ) -> list[AgentStep]:
        await self.get_run(agent_run_id, tenant_id=tenant_id)

        return await self.step_repository.list_by_run(
            agent_run_id,
        )

    async def get_approval(
        self,
        approval_request_id: uuid.UUID,
        tenant_id: uuid.UUID | None = None,
    ) -> ApprovalRequest:
        approval = (
            await self.approval_repository.get_by_id_for_tenant(
                approval_request_id,
                tenant_id,
            )
            if tenant_id is not None
            else await self.approval_repository.get_by_id(
                approval_request_id,
            )
        )

        if approval is None:
            raise ResourceNotFoundError(
                "Approval request not found.",
            )

        return approval


    async def get_refund_approval_review(
        self,
        approval_request_id: uuid.UUID,
        tenant_id: uuid.UUID | None = None,
    ) -> RefundApprovalReviewRead:
        approval = await self.get_approval(
            approval_request_id,
            tenant_id=tenant_id,
        )

        metadata = dict(
            approval.approval_metadata or {}
        )

        action_type = str(
            metadata.get("action_type")
            or "draft_review"
        )

        if action_type != "refund_recommendation":
            raise BusinessRuleError(
                "This approval request is not a refund "
                "recommendation."
            )

        refund_eligibility = metadata.get(
            "refund_eligibility"
        )

        return RefundApprovalReviewRead(
            approval_request_id=approval.id,
            agent_run_id=approval.agent_run_id,
            approval_status=approval.status.value,
            action_type=action_type,
            order_reference=metadata.get(
                "order_reference"
            ),
            order_ownership_verified=bool(
                metadata.get(
                    "order_ownership_verified",
                    False,
                )
            ),
            refund_eligibility=refund_eligibility,
            policy_sources=list(
                metadata.get("policy_sources") or []
            ),
            draft_content=approval.draft_content,
            approval_reason=approval.reason,
        )

    async def get_payment_issue_approval_review(
        self,
        approval_request_id: uuid.UUID,
        tenant_id: uuid.UUID | None = None,
    ) -> PaymentIssueApprovalReviewRead:
        approval = await self.get_approval(
            approval_request_id,
            tenant_id=tenant_id,
        )

        metadata = dict(
            approval.approval_metadata or {}
        )

        action_type = str(
            metadata.get("action_type")
            or "draft_review"
        )

        if action_type != "payment_issue_recommendation":
            raise BusinessRuleError(
                "This approval request is not a payment issue "
                "recommendation."
            )

        payment_issue_analysis = metadata.get(
            "payment_issue_analysis"
        )
        evidence_snapshot = metadata.get(
            "evidence_snapshot"
        )

        return PaymentIssueApprovalReviewRead(
            approval_request_id=approval.id,
            agent_run_id=approval.agent_run_id,
            approval_status=approval.status.value,
            action_type=action_type,
            order_reference=metadata.get("order_reference"),
            requested_reference=metadata.get(
                "requested_reference"
            ),
            order_reference_type=metadata.get(
                "order_reference_type"
            ),
            order_ownership_verified=bool(
                metadata.get(
                    "order_ownership_verified",
                    False,
                )
            ),
            payment_issue_analysis=(
                PaymentIssueAnalysisRead.model_validate(
                    payment_issue_analysis
                )
                if payment_issue_analysis is not None
                else None
            ),
            policy_sources=[
                PaymentIssuePolicySourceRead.model_validate(
                    source
                )
                for source in list(
                    metadata.get("policy_sources") or []
                )
            ],
            evidence_snapshot=(
                PaymentIssueEvidenceSnapshotRead.model_validate(
                    evidence_snapshot
                )
                if evidence_snapshot is not None
                else None
            ),
            draft_content=approval.draft_content,
            approval_reason=approval.reason,
        )

    async def get_escalation_approval_review(
        self,
        approval_request_id: uuid.UUID,
        tenant_id: uuid.UUID | None = None,
    ) -> EscalationApprovalReviewRead:
        approval = await self.get_approval(
            approval_request_id,
            tenant_id=tenant_id,
        )

        metadata = dict(
            approval.approval_metadata or {}
        )

        escalation_routing = metadata.get(
            "escalation_routing"
        )

        if escalation_routing is None:
            raise BusinessRuleError(
                "This approval request does not include escalation "
                "routing metadata."
            )

        agent_run = (
            await self.run_repository.get_by_id_for_tenant(
                approval.agent_run_id,
                tenant_id,
            )
            if tenant_id is not None
            else await self.run_repository.get_by_id(
                approval.agent_run_id
            )
        )

        if agent_run is None:
            raise ResourceNotFoundError("Agent run not found.")

        routing_model = EscalationRoutingRead.model_validate(
            escalation_routing
        )

        due_at = routing_model.due_at
        current_breached = routing_model.breached

        if due_at is not None:
            current_breached = datetime.now(timezone.utc) > due_at

        return EscalationApprovalReviewRead(
            approval_request_id=approval.id,
            agent_run_id=approval.agent_run_id,
            approval_status=approval.status.value,
            ticket_id=agent_run.ticket_id,
            intent=metadata.get("intent"),
            risk_level=metadata.get("risk_level"),
            action_type=str(
                metadata.get("action_type") or "draft_review"
            ),
            handoff_type=str(
                metadata.get("escalation_handoff_type")
                or routing_model.handoff_type
            ),
            queue=str(
                metadata.get("escalation_queue")
                or routing_model.queue
            ),
            priority=str(
                metadata.get("escalation_priority")
                or routing_model.priority
            ),
            requires_human=bool(
                metadata.get("requires_human_handoff")
                if metadata.get("requires_human_handoff") is not None
                else routing_model.requires_human
            ),
            requires_supervisor=bool(
                metadata.get("requires_supervisor")
                if metadata.get("requires_supervisor") is not None
                else routing_model.requires_supervisor
            ),
            sla_minutes=(
                metadata.get("sla_minutes")
                if metadata.get("sla_minutes") is not None
                else routing_model.sla_minutes
            ),
            sla_due_at=due_at,
            sla_breached=current_breached,
            reason_codes=list(
                metadata.get("escalation_reason_codes")
                or routing_model.reason_codes
            ),
            explanation=str(
                metadata.get("escalation_explanation")
                or routing_model.explanation
            ),
            draft_content=approval.draft_content,
            approval_reason=approval.reason,
            escalation_routing=routing_model.model_copy(
                update={"breached": current_breached}
            ),
        )

    async def get_return_replacement_approval_review(
        self,
        approval_request_id: uuid.UUID,
        tenant_id: uuid.UUID | None = None,
    ) -> ReturnReplacementApprovalReviewRead:
        approval = await self.get_approval(
            approval_request_id,
            tenant_id=tenant_id,
        )

        metadata = dict(
            approval.approval_metadata or {}
        )

        action_type = str(
            metadata.get("action_type")
            or "draft_review"
        )

        if action_type != "return_replacement_recommendation":
            raise BusinessRuleError(
                "This approval request is not a return or replacement "
                "recommendation."
            )

        return_replacement_eligibility = metadata.get(
            "return_replacement_eligibility"
        )
        evidence_snapshot = metadata.get(
            "evidence_snapshot"
        )

        return ReturnReplacementApprovalReviewRead(
            approval_request_id=approval.id,
            agent_run_id=approval.agent_run_id,
            approval_status=approval.status.value,
            action_type=action_type,
            order_reference=metadata.get("order_reference"),
            requested_reference=metadata.get(
                "requested_reference"
            ),
            order_reference_type=metadata.get(
                "order_reference_type"
            ),
            order_ownership_verified=bool(
                metadata.get(
                    "order_ownership_verified",
                    False,
                )
            ),
            return_replacement_eligibility=(
                ReturnReplacementEligibilityRead.model_validate(
                    return_replacement_eligibility
                )
                if return_replacement_eligibility is not None
                else None
            ),
            policy_sources=[
                ReturnReplacementPolicySourceRead.model_validate(
                    source
                )
                for source in list(
                    metadata.get("policy_sources") or []
                )
            ],
            evidence_snapshot=(
                ReturnReplacementEvidenceSnapshotRead.model_validate(
                    evidence_snapshot
                )
                if evidence_snapshot is not None
                else None
            ),
            draft_content=approval.draft_content,
            approval_reason=approval.reason,
        )

    async def get_cancellation_approval_review(
        self,
        approval_request_id: uuid.UUID,
        tenant_id: uuid.UUID | None = None,
    ) -> CancellationApprovalReviewRead:
        approval = await self.get_approval(
            approval_request_id,
            tenant_id=tenant_id,
        )

        metadata = dict(
            approval.approval_metadata or {}
        )

        action_type = str(
            metadata.get("action_type")
            or "draft_review"
        )

        if action_type != "cancellation_recommendation":
            raise BusinessRuleError(
                "This approval request is not a cancellation "
                "recommendation."
            )

        cancellation_eligibility = metadata.get(
            "cancellation_eligibility"
        )
        evidence_snapshot = metadata.get(
            "evidence_snapshot"
        )

        return CancellationApprovalReviewRead(
            approval_request_id=approval.id,
            agent_run_id=approval.agent_run_id,
            approval_status=approval.status.value,
            action_type=action_type,
            order_reference=metadata.get(
                "order_reference"
            ),
            requested_reference=metadata.get(
                "requested_reference"
            ),
            order_reference_type=metadata.get(
                "order_reference_type"
            ),
            order_ownership_verified=bool(
                metadata.get(
                    "order_ownership_verified",
                    False,
                )
            ),
            cancellation_eligibility=(
                CancellationEligibilityRead.model_validate(
                    cancellation_eligibility
                )
                if cancellation_eligibility is not None
                else None
            ),
            policy_sources=[
                CancellationPolicySourceRead.model_validate(
                    source
                )
                for source in list(
                    metadata.get("policy_sources") or []
                )
            ],
            evidence_snapshot=(
                CancellationEvidenceSnapshotRead.model_validate(
                    evidence_snapshot
                )
                if evidence_snapshot is not None
                else None
            ),
            draft_content=approval.draft_content,
            approval_reason=approval.reason,
        )
