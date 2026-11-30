import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authorization import authorization_exception
from app.core.exceptions import BusinessRuleError, ResourceNotFoundError
from app.models.agent_run import AgentRun
from app.models.approval_request import ApprovalRequest, ApprovalStatus
from app.models.ticket_response_draft import TicketResponseDraft, TicketResponseDraftStatus
from app.models.ticket import TicketStatus
from app.models.tenant import TenantMembershipRole
from app.services.draft_validation import DraftValidator, DraftEvidence
from app.repositories.agent_run import AgentRunRepository
from app.repositories.conversation import ConversationRepository
from app.repositories.message import MessageRepository
from app.repositories.ticket import TicketRepository
from app.services.conversation_memory import ConversationMemoryService
from app.services.realtime import RealtimeEventPublisher
from app.models.user import User

class TicketResponseDraftService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.validation_service = DraftValidator()
        self.run_repository = AgentRunRepository(session)
        self.message_repository = MessageRepository(session)
        self.ticket_repository = TicketRepository(session)
        self.conversation_repository = ConversationRepository(session)

    @staticmethod
    def _ensure_actor_can_operate_on_ticket(
        *, actor: User, actor_role: TenantMembershipRole, ticket
    ) -> None:
        if actor_role in {
            TenantMembershipRole.SUPERVISOR,
            TenantMembershipRole.ADMINISTRATOR,
        }:
            return

        if (
            actor_role == TenantMembershipRole.SUPPORT_AGENT
            and ticket.assigned_to_id == actor.id
        ):
            return

        raise authorization_exception(
            "Support agents can operate only on drafts for assigned tickets.",
        )

    async def _get_draft_for_operation(
        self,
        *,
        ticket_id: uuid.UUID,
        draft_id: uuid.UUID,
        actor: User,
        actor_role: TenantMembershipRole,
    ) -> tuple[TicketResponseDraft, object]:
        stmt = select(TicketResponseDraft).where(TicketResponseDraft.id == draft_id)
        result = await self.session.execute(stmt)
        draft = result.scalar_one_or_none()
        if not draft:
            raise ResourceNotFoundError("Draft not found.")

        if draft.ticket_id != ticket_id:
            raise ResourceNotFoundError("Draft not found.")

        ticket = await self.ticket_repository.get_by_id(draft.ticket_id)
        if not ticket:
            raise ResourceNotFoundError("Ticket not found.")

        self._ensure_actor_can_operate_on_ticket(
            actor=actor,
            actor_role=actor_role,
            ticket=ticket,
        )

        return draft, ticket

    async def _ensure_source_run_approval_allows_send(
        self,
        draft: TicketResponseDraft,
    ) -> tuple[AgentRun | None, ApprovalRequest | None]:
        if draft.source_agent_run_id is None:
            if draft.approval_request_id is not None:
                raise BusinessRuleError(
                    "Draft approval is not linked to a source run.",
                )
            return None, None

        agent_run = await self.run_repository.get_by_id(draft.source_agent_run_id)
        if agent_run is None or agent_run.ticket_id != draft.ticket_id:
            raise BusinessRuleError(
                "Draft source run is not linked to this ticket.",
            )

        if not agent_run.requires_approval:
            if draft.approval_request_id is not None:
                raise BusinessRuleError(
                    "Draft approval is linked to a run that does not require approval.",
                )
            return agent_run, None

        approval = await self._get_authoritative_approval(
            source_agent_run=agent_run,
            approval_request_id=draft.approval_request_id,
        )

        if approval.status == ApprovalStatus.REJECTED:
            raise BusinessRuleError("Approval was rejected.")

        if approval.status == ApprovalStatus.CANCELLED:
            raise BusinessRuleError("Approval was cancelled.")

        if approval.status == ApprovalStatus.APPROVED:
            other_statuses = {
                candidate.status
                for candidate in agent_run.approval_requests
                if candidate.id != approval.id
            }
            if ApprovalStatus.PENDING in other_statuses:
                raise BusinessRuleError("Approval is pending.")
            if ApprovalStatus.REJECTED in other_statuses:
                raise BusinessRuleError("Approval was rejected.")
            if ApprovalStatus.CANCELLED in other_statuses:
                raise BusinessRuleError("Approval was cancelled.")
            return agent_run, approval

        raise BusinessRuleError("Approval is pending.")

    async def _get_authoritative_approval(
        self,
        *,
        source_agent_run: AgentRun,
        approval_request_id: uuid.UUID | None,
    ) -> ApprovalRequest:
        approvals = list(source_agent_run.approval_requests)

        if approval_request_id is not None:
            approval = next(
                (
                    candidate
                    for candidate in approvals
                    if candidate.id == approval_request_id
                ),
                None,
            )
            if approval is None:
                raise BusinessRuleError(
                    "Draft approval is not linked to the source run.",
                )
            return approval

        if not approvals:
            raise BusinessRuleError(
                "Approval request is required for this source run.",
            )

        if len(approvals) > 1:
            raise BusinessRuleError(
                "Source run has multiple approval requests; bind a single approval.",
            )

        return approvals[0]

    async def _has_other_pending_ticket_approval(
        self,
        *,
        ticket_id: uuid.UUID,
        approval_request_id: uuid.UUID,
    ) -> bool:
        statement = (
            select(ApprovalRequest)
            .join(AgentRun, ApprovalRequest.agent_run_id == AgentRun.id)
            .where(
                AgentRun.ticket_id == ticket_id,
                ApprovalRequest.id != approval_request_id,
                ApprovalRequest.status == ApprovalStatus.PENDING,
            )
            .limit(1)
        )
        result = await self.session.execute(statement)
        return result.scalar_one_or_none() is not None

    @staticmethod
    def _validation_evidence_for_draft(
        draft: TicketResponseDraft,
    ) -> DraftEvidence:
        return DraftEvidence()

    async def get_active_draft(self, ticket_id: uuid.UUID) -> TicketResponseDraft | None:
        stmt = (
            select(TicketResponseDraft)
            .where(
                TicketResponseDraft.ticket_id == ticket_id,
                TicketResponseDraft.status.in_([TicketResponseDraftStatus.DRAFT, TicketResponseDraftStatus.VALIDATED, TicketResponseDraftStatus.BLOCKED])
            )
            .order_by(TicketResponseDraft.created_at.desc())
            .limit(1)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def create_draft(
        self,
        *,
        ticket_id: uuid.UUID,
        author_id: uuid.UUID,
        actor: User,
        actor_role: TenantMembershipRole,
        current_text: str,
        source_agent_run_id: uuid.UUID | None = None,
        approval_request_id: uuid.UUID | None = None,
    ) -> TicketResponseDraft:
        ticket = await self.ticket_repository.get_by_id(ticket_id)
        if not ticket:
            raise ResourceNotFoundError("Ticket not found.")

        self._ensure_actor_can_operate_on_ticket(
            actor=actor,
            actor_role=actor_role,
            ticket=ticket,
        )

        authoritative_approval_id: uuid.UUID | None = None
        if source_agent_run_id is not None:
            source_run = await self.run_repository.get_by_id(source_agent_run_id)
            if source_run is None or source_run.ticket_id != ticket_id:
                raise BusinessRuleError(
                    "Draft source run is not linked to this ticket.",
                )
            if source_run.requires_approval:
                approval = await self._get_authoritative_approval(
                    source_agent_run=source_run,
                    approval_request_id=approval_request_id,
                )
                authoritative_approval_id = approval.id
            elif approval_request_id is not None:
                raise BusinessRuleError(
                    "Approval request cannot be bound to a non-approval source run.",
                )
        elif approval_request_id is not None:
            raise BusinessRuleError(
                "Approval request cannot be bound without a source run.",
            )

        # Check if an active draft already exists
        active_draft = await self.get_active_draft(ticket_id)
        if active_draft:
            raise BusinessRuleError("An active draft already exists for this ticket.")

        draft = TicketResponseDraft(
            ticket_id=ticket_id,
            author_user_id=author_id,
            source_agent_run_id=source_agent_run_id,
            approval_request_id=authoritative_approval_id,
            original_ai_text=current_text,
            current_text=current_text,
            status=TicketResponseDraftStatus.DRAFT,
        )
        self.session.add(draft)
        await self.session.commit()
        await self.session.refresh(draft)
        return draft

    async def update_draft(
        self,
        *,
        ticket_id: uuid.UUID,
        draft_id: uuid.UUID,
        current_text: str,
        expected_version: int,
        author_id: uuid.UUID,
        actor: User,
        actor_role: TenantMembershipRole,
    ) -> TicketResponseDraft:
        draft, _ = await self._get_draft_for_operation(
            ticket_id=ticket_id,
            draft_id=draft_id,
            actor=actor,
            actor_role=actor_role,
        )

        if draft.version != expected_version:
            raise BusinessRuleError("Draft has been modified by someone else (stale version).")

        if draft.status == TicketResponseDraftStatus.SENT:
            raise BusinessRuleError("Draft has already been sent.")

        if draft.status == TicketResponseDraftStatus.DISCARDED:
            raise BusinessRuleError("Cannot edit a discarded draft.")

        draft.current_text = current_text
        draft.version += 1
        draft.status = TicketResponseDraftStatus.DRAFT
        draft.updated_at = datetime.now(timezone.utc)
        
        await self.session.commit()
        await self.session.refresh(draft)
        return draft

    async def validate_draft(
        self,
        *,
        ticket_id: uuid.UUID,
        draft_id: uuid.UUID,
        actor: User,
        actor_role: TenantMembershipRole,
    ) -> dict:
        draft, _ = await self._get_draft_for_operation(
            ticket_id=ticket_id,
            draft_id=draft_id,
            actor=actor,
            actor_role=actor_role,
        )

        result = self.validation_service.validate(
            draft.current_text,
            evidence=self._validation_evidence_for_draft(draft),
        )
        return {
            "status": "safe" if result.is_valid else "blocked",
            "allowed": result.is_valid,
            "reason_codes": result.violations,
            "warnings": [],
            "sanitized_text": result.content if result.is_valid else None,
        }

    async def discard_draft(
        self,
        *,
        ticket_id: uuid.UUID,
        draft_id: uuid.UUID,
        actor: User,
        actor_role: TenantMembershipRole,
    ) -> None:
        draft, _ = await self._get_draft_for_operation(
            ticket_id=ticket_id,
            draft_id=draft_id,
            actor=actor,
            actor_role=actor_role,
        )

        if draft.status == TicketResponseDraftStatus.SENT:
            raise BusinessRuleError("Draft has already been sent.")

        draft.status = TicketResponseDraftStatus.DISCARDED
        await self.session.commit()


    async def send_draft(
        self,
        *,
        ticket_id: uuid.UUID,
        draft_id: uuid.UUID,
        author_id: uuid.UUID,
        actor: User,
        actor_role: TenantMembershipRole,
        expected_version: int,
        next_status: TicketStatus | None = None,
        attachments: list[dict] | None = None,
    ) -> dict:
        draft, ticket = await self._get_draft_for_operation(
            ticket_id=ticket_id,
            draft_id=draft_id,
            actor=actor,
            actor_role=actor_role,
        )

        if draft.version != expected_version:
            raise BusinessRuleError("Draft has been modified by someone else (stale version).")

        if draft.status == TicketResponseDraftStatus.SENT:
            raise BusinessRuleError("Draft has already been sent.")

        if draft.status == TicketResponseDraftStatus.DISCARDED:
            raise BusinessRuleError("Cannot send a discarded draft.")

        if next_status is not None:
            raise BusinessRuleError(
                "next_status transitions are not supported by draft send.",
            )

        _, approval = await self._ensure_source_run_approval_allows_send(draft)
        
        # Validate
        validation_result = self.validation_service.validate(
            draft.current_text,
            evidence=self._validation_evidence_for_draft(draft),
        )
        if not validation_result.is_valid:
            draft.status = TicketResponseDraftStatus.BLOCKED
            await self.session.commit()
            
            errors = [
                {"code": v, "message": f"Validation failed: {v}"}
                for v in validation_result.violations
            ]
            
            from app.core.exceptions import DraftValidationError
            raise DraftValidationError("This response cannot be sent yet.", errors)

        try:

            conversations = await self.conversation_repository.list_by_ticket(
                draft.ticket_id
            )
            conversation = conversations[0] if conversations else None
            if conversation is None:
                raise ResourceNotFoundError("Conversation not found.")

            from app.models.message import (
                MessageSenderType,
                MessageVisibility,
            )
            sent_at = datetime.now(timezone.utc)
            message = await self.message_repository.create(
                conversation=conversation,
                sender_id=author_id,
                sender_type=MessageSenderType.SUPPORT_AGENT,
                visibility=MessageVisibility.CUSTOMER_VISIBLE,
                content=draft.current_text,
                redacted_content=None,
                model_generated=False,
                message_metadata={
                    "source_draft_id": str(draft.id),
                    "source_agent_run_id": (
                        str(draft.source_agent_run_id)
                        if draft.source_agent_run_id
                        else None
                    ),
                    "delivery_channel": "web",
                    "delivery_status": "recorded",
                },
                created_at=sent_at,
                attachments=attachments or [],
            )
            if ticket.first_response_at is None:
                ticket.first_response_at = sent_at

            draft.status = TicketResponseDraftStatus.SENT
            draft.sent_at = sent_at
            draft.sent_message_id = message.id
            draft.version += 1

            from app.services.ticket_lifecycle import TicketLifecycleService
            lifecycle_svc = TicketLifecycleService(self.session)

            await ConversationMemoryService(self.session).mark_summary_stale(
                ticket_id=draft.ticket_id,
                reason="draft_sent",
            )

            if (
                approval is not None
                and ticket.status == TicketStatus.WAITING_FOR_APPROVAL
                and not await self._has_other_pending_ticket_approval(
                    ticket_id=draft.ticket_id,
                    approval_request_id=approval.id,
                )
            ):
                await lifecycle_svc.handle_approval_reviewed(
                    ticket_id=draft.ticket_id,
                    actor_user_id=author_id,
                    commit=False,
                )

            await self.session.commit()
            await self.session.refresh(draft)
        except Exception:
            await self.session.rollback()
            raise

        await RealtimeEventPublisher().publish_message_committed(
            ticket_id=draft.ticket_id,
            message=message,
        )

        return {
            "draft": draft,
            "message_id": message.id,
            "ticket_status": ticket.status
        }
