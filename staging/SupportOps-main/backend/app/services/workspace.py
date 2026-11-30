"""WorkspaceService — composes all data sources for the unified agent workspace.

GET /tickets/{ticket_id}/workspace is a read-only endpoint.  Opening the
workspace MUST NOT trigger any mutation (no AI run, no approval, no note,
no lifecycle change, no assignment, no memory refresh).

Each optional section is fetched with best-effort: an exception in a
non-critical section sets that section to None and continues.
"""
from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import ResourceNotFoundError
from app.models.agent_run import AgentRun
from app.models.approval_request import ApprovalRequest
from app.models.conversation import Conversation
from app.models.customer import Customer
from app.models.message import Message
from app.models.notification import Notification
from app.models.order import Order
from app.models.ticket import Ticket, TicketStatus
from app.models.ticket_assignment import TicketAssignment
from app.models.ticket_assignment_event import TicketAssignmentEvent
from app.models.ticket_internal_note import TicketInternalNote
from app.models.ticket_summary_snapshot import TicketSummarySnapshot
from app.models.tenant import TenantMembershipRole
from app.models.user import User
from app.schemas.assignment import TicketAssignmentEventRead
from app.schemas.internal_note import TicketInternalNoteRead
from app.schemas.order import OrderRead
from app.schemas.ticket import TicketRead
from app.schemas.ticket_lifecycle import TicketLifecycleRead
from app.schemas.workspace import (
    AIContextRead,
    AISuggestionRead,
    AllowedActionsRead,
    HandoffContextRead,
    SLASummaryRead,
    WorkspaceConversationRead,
    WorkspaceCustomerRead,
    WorkspaceLinksRead,
    WorkspaceNotificationSummaryRead,
    WorkspaceRead,
    WorkspaceResponseWorkflowRead,
)
from app.services.assignment import AssignmentService
from app.services.sla_alerts import SLAAlertService
from app.services.ticket_lifecycle import VALID_TRANSITIONS
from app.services.ticket_sla import TicketSLAService
from app.services.ticket_response_draft import TicketResponseDraftService
from app.schemas.response_draft import TicketResponseDraftRead

_SUPERVISORY = {
    TenantMembershipRole.SUPERVISOR,
    TenantMembershipRole.ADMINISTRATOR,
}

# Maximum messages returned inline (avoids oversized responses)
_MAX_INLINE_MESSAGES = 50
_MAX_INLINE_NOTIFICATIONS = 5


class WorkspaceService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # ------------------------------------------------------------------
    # Public entry point
    # ------------------------------------------------------------------

    async def build_workspace(
        self,
        ticket_id: uuid.UUID,
        actor: User,
        actor_role: TenantMembershipRole,
    ) -> WorkspaceRead:
        # Ticket is mandatory — raises 404 if not found
        ticket = await self._get_ticket(ticket_id)

        # Parallel soft fetches for all optional sections
        customer = await self._try(self._get_customer, ticket.customer_id)
        order = await self._try(self._get_latest_order, ticket.customer_id)
        conversation = await self._try(self._get_conversation, ticket_id)
        notes = await self._try(self._get_notes, ticket_id)
        assignment = await self._try(self._get_assignment, ticket_id)
        assignment_history = await self._try(
            self._get_assignment_history, ticket_id
        ) or []
        lifecycle = await self._try(self._get_lifecycle, ticket_id)
        approval_dict = await self._try(self._get_approval_dict, ticket_id)
        latest_run = await self._try(self._get_latest_run, ticket_id)
        if conversation is not None:
            conversation._ai_activity = self._safe_ai_activity(
                latest_run,
            )
        memory = await self._try(self._get_memory_context, ticket_id)
        sla = self._compute_sla(ticket, latest_run)
        notifications = await self._try(self._get_notification_summary, ticket_id)
        response_workflow = await self._try(self._get_response_workflow, ticket_id, latest_run, approval_dict, actor)

        # Schemas
        ticket_read = await self._ticket_read(ticket)
        customer_read = self._customer_read(customer) if customer else None
        order_read = OrderRead.model_validate(order) if order else None
        conversation_read = (
            self._conversation_read(conversation)
            if conversation
            else None
        )
        note_reads = (
            [
                TicketInternalNoteRead.model_validate(self._note_dict(n))
                for n in notes
            ]
            if notes
            else []
        )
        assignment_read = (
            AssignmentService.assignment_to_read(assignment)
            if assignment
            else None
        )
        assignment_history_reads = [
            TicketAssignmentEventRead.model_validate(ev)
            for ev in assignment_history
        ]
        lifecycle_read = self._lifecycle_read(ticket) if lifecycle or ticket else None
        ai_context = self._ai_context(
            latest_run,
            ticket=ticket,
            order=order,
            conversation=conversation,
            approval=approval_dict,
        )

        allowed = self._compute_allowed_actions(
            actor, actor_role, ticket, assignment
        )
        links = self._compute_links(ticket, approval_dict, latest_run)

        return WorkspaceRead(
            ticket=ticket_read,
            customer=customer_read,
            order=order_read,
            conversation=conversation_read,
            internal_notes=note_reads,
            assignment=assignment_read,
            assignment_history=assignment_history_reads,
            lifecycle=lifecycle_read,
            approval=approval_dict,
            latest_agent_run=self._run_dict(latest_run) if latest_run else None,
            ai_context=ai_context,
            handoff_context=self._handoff_context(
                conversation,
                latest_run,
                approval_dict,
            ),
            memory_context=memory,
            sla=sla,
            notifications=notifications or WorkspaceNotificationSummaryRead(),
            allowed_actions=allowed,
            response_workflow=response_workflow,
            links=links,
        )

    # ------------------------------------------------------------------
    # Data fetchers
    # ------------------------------------------------------------------

    async def _get_ticket(self, ticket_id: uuid.UUID) -> Ticket:
        ticket = await self.session.get(Ticket, ticket_id)
        if ticket is None:
            raise ResourceNotFoundError("Ticket not found.")
        return ticket

    async def _ticket_read(self, ticket: Ticket) -> TicketRead:
        read = TicketRead.model_validate(ticket)
        result = await self.session.execute(
            select(TicketSummarySnapshot)
            .where(
                TicketSummarySnapshot.ticket_id == ticket.id,
                TicketSummarySnapshot.is_current.is_(True),
            )
            .order_by(TicketSummarySnapshot.generated_at.desc())
        )
        snapshots = list(result.scalars().all())
        if snapshots:
            read.summary_generated_at = max(snapshot.generated_at for snapshot in snapshots)
            read.summary_current = True
        else:
            read.summary_current = False
        return read

    async def _get_customer(self, customer_id: uuid.UUID) -> Customer | None:
        result = await self.session.execute(
            select(Customer, User)
            .join(User, User.id == Customer.user_id)
            .where(Customer.id == customer_id)
        )
        row = result.first()
        if row is None:
            return None
        customer, user = row
        # Attach display fields dynamically so we can build WorkspaceCustomerRead
        customer._ws_email = user.email
        customer._ws_full_name = user.full_name
        return customer

    async def _get_latest_order(self, customer_id: uuid.UUID) -> Order | None:
        result = await self.session.execute(
            select(Order)
            .options(selectinload(Order.items))
            .where(Order.customer_id == customer_id)
            .order_by(Order.created_at.desc())
            .limit(1)
        )
        return result.scalars().first()

    async def _get_conversation(self, ticket_id: uuid.UUID) -> Conversation | None:
        conv_result = await self.session.execute(
            select(Conversation)
            .where(Conversation.ticket_id == ticket_id)
            .options(
                selectinload(Conversation.owner_user),
                selectinload(Conversation.support_channel),
            )
            .order_by(Conversation.created_at.desc())
            .limit(1)
        )
        conversation = conv_result.scalars().first()
        if conversation is None:
            return None
        # Attach last N messages
        msg_result = await self.session.execute(
            select(Message)
            .where(Message.conversation_id == conversation.id)
            .options(
                selectinload(Message.attachments),
                selectinload(Message.sender),
            )
            .order_by(Message.created_at.desc())
            .limit(_MAX_INLINE_MESSAGES)
        )
        conversation._ws_messages = list(reversed(msg_result.scalars().all()))
        return conversation

    async def _get_notes(self, ticket_id: uuid.UUID) -> list[TicketInternalNote]:
        result = await self.session.execute(
            select(TicketInternalNote)
            .where(TicketInternalNote.ticket_id == ticket_id)
            .options(selectinload(TicketInternalNote.author))
            .order_by(TicketInternalNote.created_at)
        )
        return list(result.scalars().all())

    async def _get_assignment(self, ticket_id: uuid.UUID) -> TicketAssignment | None:
        from app.models.support_agent import SupportAgentProfile

        result = await self.session.execute(
            select(TicketAssignment)
            .where(TicketAssignment.ticket_id == ticket_id)
            .where(TicketAssignment.status == "active")
            .options(
                selectinload(TicketAssignment.queue),
                selectinload(TicketAssignment.agent_profile).selectinload(
                    SupportAgentProfile.user
                ),
            )
            .limit(1)
        )
        return result.scalars().first()

    async def _get_assignment_history(
        self, ticket_id: uuid.UUID
    ) -> list[TicketAssignmentEvent]:
        result = await self.session.execute(
            select(TicketAssignmentEvent)
            .where(TicketAssignmentEvent.ticket_id == ticket_id)
            .order_by(TicketAssignmentEvent.created_at.desc())
            .limit(20)
        )
        return list(result.scalars().all())

    async def _get_lifecycle(self, ticket_id: uuid.UUID) -> Ticket | None:
        return await self.session.get(Ticket, ticket_id)

    async def _get_approval_dict(
        self, ticket_id: uuid.UUID
    ) -> dict[str, Any] | None:
        result = await self.session.execute(
            select(ApprovalRequest)
            .join(AgentRun, ApprovalRequest.agent_run_id == AgentRun.id)
            .where(AgentRun.ticket_id == ticket_id)
            .order_by(ApprovalRequest.created_at.desc())
            .limit(1)
        )
        approval = result.scalars().first()
        if approval is None:
            return None
        return {
            "id": str(approval.id),
            "agent_run_id": str(approval.agent_run_id),
            "status": approval.status.value,
            "reason": approval.reason,
            "draft_content": approval.draft_content,
            "reviewer_notes": approval.reviewer_notes,
            "reviewed_at": (
                approval.reviewed_at.isoformat() if approval.reviewed_at else None
            ),
            "created_at": approval.created_at.isoformat(),
        }

    async def _get_latest_run(self, ticket_id: uuid.UUID) -> AgentRun | None:
        result = await self.session.execute(
            select(AgentRun)
            .where(AgentRun.ticket_id == ticket_id)
            .options(selectinload(AgentRun.steps))
            .order_by(AgentRun.created_at.desc())
            .limit(1)
        )
        return result.scalars().first()

    async def _get_memory_context(
        self, ticket_id: uuid.UUID
    ) -> dict[str, Any] | None:
        from app.services.support_context import SupportContextService

        try:
            return await SupportContextService(self.session).build_ticket_context(
                ticket_id
            )
        except Exception:
            return None

    async def _get_notification_summary(
        self, ticket_id: uuid.UUID
    ) -> WorkspaceNotificationSummaryRead:
        result = await self.session.execute(
            select(Notification)
            .where(Notification.ticket_id == ticket_id)
            .order_by(Notification.created_at.desc())
            .limit(_MAX_INLINE_NOTIFICATIONS)
        )
        recs = list(result.scalars().all())
        unread_count = sum(1 for n in recs if not n.read_at)
        return {
            "unread_count": unread_count,
            "latest_notifications": [
                {
                    "id": str(n.id),
                    "type": n.notification_type.value,
                    "title": n.title,
                    "created_at": n.created_at.isoformat(),
                    "is_read": bool(n.read_at),
                }
                for n in recs
            ],
        }

    async def _get_response_workflow(
        self,
        ticket_id: uuid.UUID,
        latest_run: AgentRun | None,
        approval_dict: dict[str, Any] | None,
        actor: User,
    ) -> WorkspaceResponseWorkflowRead | None:
        svc = TicketResponseDraftService(self.session)
        draft = await svc.get_active_draft(ticket_id)
        
        ai_suggestion = latest_run.draft_response if latest_run else None
        
        validation = None
        if draft:
            validation = await svc.validate_draft(draft.id, draft.current_text)

        can_create = draft is None
        can_edit = draft is not None
        can_validate = draft is not None
        
        can_send = False
        block_reason = None
        
        if draft:
            if validation and not validation["allowed"]:
                block_reason = "Draft has validation errors."
            elif latest_run and latest_run.status.value == "waiting_for_approval" and draft.source_agent_run_id is not None and draft.current_text == draft.original_ai_text:
                block_reason = "Approval is pending."
            else:
                can_send = True
                
        return WorkspaceResponseWorkflowRead(
            ai_suggestion=ai_suggestion,
            active_draft=TicketResponseDraftRead.model_validate(draft) if draft else None,
            validation=validation,
            can_create_draft=can_create,
            can_edit_draft=can_edit,
            can_validate=can_validate,
            can_send=can_send,
            send_block_reason=block_reason,
        )

    # ------------------------------------------------------------------
    # Data mappers & calculators
    # ------------------------------------------------------------------

    def _customer_read(self, customer: Customer) -> WorkspaceCustomerRead:
        return WorkspaceCustomerRead(
            id=customer.id,
            user_id=customer.user_id,
            email=getattr(customer, "_ws_email", ""),
            full_name=getattr(customer, "_ws_full_name", ""),
            external_customer_id=customer.external_customer_id,
            phone=customer.phone,
            risk_flag=customer.risk_flag,
        )

    def _conversation_read(
        self, conversation: Conversation
    ) -> WorkspaceConversationRead:
        msgs = getattr(conversation, "_ws_messages", [])

        def sender_name(message: Message) -> str | None:
            eager_sender = getattr(message, "_ws_sender", None)
            if eager_sender is not None:
                return getattr(eager_sender, "full_name", None)
            if "sender" in getattr(message, "__dict__", {}):
                sender = getattr(message, "sender", None)
                return sender.full_name if sender else None
            return None

        return WorkspaceConversationRead(
            id=conversation.id,
            ticket_id=conversation.ticket_id,
            status=str(conversation.status.value),
            channel=str(conversation.channel.value),
            created_at=conversation.created_at,
            owner=conversation.owner,
            runtime_state=conversation.runtime_state.value,
            ai_assistance_available=conversation.ai_assistance_available,
            handoff=conversation.handoff,
            ai_activity=self._ai_activity(conversation),
            message_count=len(msgs),
            messages=[
                {
                    "id": str(m.id),
                    "sender_type": str(m.sender_type.value),
                    "sender_user_id": str(m.sender_id) if m.sender_id else None,
                    "sender_name": sender_name(m),
                    "content": m.content,
                    "created_at": m.created_at.isoformat(),
                    "delivered_at": (
                        m.delivered_at.isoformat()
                        if m.delivered_at
                        else None
                    ),
                    "read_at": (
                        m.read_at.isoformat()
                        if m.read_at
                        else None
                    ),
                    "attachments": [
                        {
                            "storage_key": a.storage_key,
                            "file_name": a.file_name,
                        }
                        for a in m.attachments
                    ]
                }
                for m in msgs
            ],
        )

    def _handoff_context(
        self,
        conversation: Conversation | None,
        run: AgentRun | None,
        approval: dict[str, Any] | None,
    ) -> HandoffContextRead | None:
        if conversation is None:
            return None
        state = dict(run.state_json or {}) if run else {}
        completed: list[str] = []
        if state.get("order_context"):
            completed.append("Customer/order context checked")
        if state.get("refund_eligibility"):
            completed.append("Refund eligibility checked")
        if state.get("return_replacement_eligibility"):
            completed.append("Return/replacement eligibility checked")
        if state.get("payment_issue_analysis"):
            completed.append("Payment issue analysis checked")
        if state.get("cancellation_eligibility"):
            completed.append("Cancellation eligibility checked")

        human_action_needed = None
        if approval and approval.get("status") == "pending":
            human_action_needed = "Review pending approval"
        elif conversation.handoff_reason:
            human_action_needed = "Continue human support"

        return HandoffContextRead(
            pending=conversation.handoff["pending"],
            reason=conversation.handoff_reason,
            target_queue_id=conversation.handoff_target_queue_id,
            requested_at=conversation.handoff_requested_at,
            accepted_at=conversation.handoff_accepted_at,
            completed=completed,
            human_action_needed=human_action_needed,
        )

    @classmethod
    def _ai_activity(
        cls,
        conversation: Conversation,
    ) -> list[dict[str, Any]]:
        return list(conversation.ai_activity)

    @classmethod
    def _safe_ai_activity(
        cls,
        run: AgentRun | None,
    ) -> list[dict[str, Any]]:
        if run is None:
            return []
        activity = [
            {
                "event_type": "ai.started",
                "label": "SupGent AI started working",
                "agent_run_id": run.id,
                "agent_step_id": None,
                "occurred_at": run.started_at or run.created_at,
            }
        ]
        for step in list(run.steps or [])[-8:]:
            activity.append(
                {
                    "event_type": "ai.step_completed",
                    "label": cls._safe_step_label(step.step_name),
                    "agent_run_id": run.id,
                    "agent_step_id": step.id,
                    "occurred_at": (
                        step.completed_at
                        or step.started_at
                        or step.created_at
                    ),
                }
            )
        if run.requires_approval:
            activity.append(
                {
                    "event_type": "ai.waiting_approval",
                    "label": "Waiting for specialist approval",
                    "agent_run_id": run.id,
                    "agent_step_id": None,
                    "occurred_at": run.completed_at or run.updated_at,
                }
            )
        elif run.status.value == "completed":
            activity.append(
                {
                    "event_type": "ai.completed",
                    "label": "SupGent AI finished working",
                    "agent_run_id": run.id,
                    "agent_step_id": None,
                    "occurred_at": run.completed_at or run.updated_at,
                }
            )
        return activity

    @staticmethod
    def _safe_step_label(
        step_name: str,
    ) -> str:
        labels = {
            "initialize_run": "Preparing support context",
            "classify_intent": "Understanding the request",
            "retrieve_context": "Checking customer context",
            "verify_order": "Checking order details",
            "evaluate_policy": "Reviewing support policy",
            "risk_assessment": "Checking whether approval is needed",
            "route_escalation": "Checking handoff options",
            "draft_response": "Drafting a response",
        }
        return labels.get(step_name, "SupGent AI checked a support step")

    @staticmethod
    def _note_dict(note: TicketInternalNote) -> dict[str, Any]:
        author = note.author
        return {
            "id": note.id,
            "ticket_id": note.ticket_id,
            "author_id": note.author_user_id,
            "author_name": author.full_name if author else "Unknown",
            "author_role": author.role.value if author else "unknown",
            "body": note.body,
            "is_edited": note.is_edited,
            "edited_at": note.edited_at,
            "created_at": note.created_at,
            "updated_at": note.updated_at,
        }

    @staticmethod
    def _lifecycle_read(ticket: Ticket) -> TicketLifecycleRead:
        return TicketLifecycleRead(
            ticket_id=ticket.id,
            status=ticket.status,
            feedback_state=ticket.feedback_state,
            resolved_at=ticket.resolved_at,
            closed_at=ticket.closed_at,
            reopened_at=ticket.reopened_at,
            resolution_code=ticket.resolution_code,
            resolution_summary=ticket.resolution_summary,
            closure_reason=ticket.closure_reason,
            last_status_changed_at=ticket.last_status_changed_at,
        )

    def _ai_context(
        self,
        run: AgentRun | None,
        *,
        ticket: Ticket,
        order: Order | None,
        conversation: Conversation | None,
        approval: dict[str, Any] | None,
    ) -> AIContextRead:
        suggestions = self._build_ai_suggestions(
            run,
            ticket=ticket,
            order=order,
            conversation=conversation,
            approval=approval,
        )
        if run is None:
            return AIContextRead(suggestions=suggestions)
        state = dict(run.state_json or {})
        return AIContextRead(
            intent=run.intent,
            intent_confidence=run.confidence,
            risk=run.risk_level.value if run.risk_level else None,
            reason_codes=list(state.get("escalation_reason_codes") or []),
            queue_recommendation=state.get("escalation_queue"),
            handoff_type=state.get("escalation_handoff_type"),
            sla_recommendation=str(state.get("sla_minutes")) if state.get("sla_minutes") else None,
            draft_response=run.draft_response,
            agent_run_id=run.id,
            agent_run_status=run.status.value,
            suggestions=suggestions,
        )

    @staticmethod
    def _clean_customer_reply(text: str | None) -> str:
        if not text:
            return ""
        forbidden_markers = (
            "policy reference:",
            "guidance",
            "version ",
            "trace id",
            "agent run",
            "internal recommendation",
            "risk level",
            "workflow",
            "latest_shipment_event",
        )
        lines: list[str] = []
        for line in text.splitlines():
            lowered = line.lower()
            if any(marker in lowered for marker in forbidden_markers):
                continue
            if "TKT-" in line:
                continue
            lines.append(line.strip())
        return " ".join(line for line in lines if line).strip()

    @staticmethod
    def _latest_customer_message(conversation: Conversation | None) -> str:
        messages = getattr(conversation, "_ws_messages", []) if conversation else []
        for message in reversed(messages):
            if getattr(message, "sender_type", None) == "customer":
                return str(getattr(message, "content", "") or "").strip()
        return ""

    @staticmethod
    def _attachment_count(conversation: Conversation | None) -> int:
        messages = getattr(conversation, "_ws_messages", []) if conversation else []
        return sum(len(getattr(message, "attachments", []) or []) for message in messages)

    def _build_ai_suggestions(
        self,
        run: AgentRun | None,
        *,
        ticket: Ticket,
        order: Order | None,
        conversation: Conversation | None,
        approval: dict[str, Any] | None,
    ) -> list[AISuggestionRead]:
        state = dict(run.state_json or {}) if run else {}
        intent = str((run.intent if run else None) or ticket.category.value)
        draft = self._clean_customer_reply(run.draft_response if run else None)
        latest_customer_message = self._latest_customer_message(conversation)
        attachment_count = self._attachment_count(conversation)
        order_number = getattr(order, "order_number", None)
        order_reference = f" {order_number}" if order_number else ""
        provider = str(state.get("draft_provider") or "deterministic")
        fallback_reason = state.get("draft_fallback_reason")
        requires_approval = bool(
            ticket.status == TicketStatus.WAITING_FOR_APPROVAL
            or (approval and approval.get("status") == "pending")
            or (run and run.requires_approval)
        )

        def suggestion(
            *,
            suffix: str,
            rank: int,
            label: str,
            reply: str,
            action: str,
            evidence: str,
            confidence: str,
            recommended: bool = False,
            approval_required: bool | None = None,
            attachment_notice: str | None = None,
        ) -> AISuggestionRead:
            return AISuggestionRead(
                id=f"{ticket.id}:{suffix}",
                rank=rank,
                label=label,
                customer_reply=reply,
                recommended_action=action,
                evidence=evidence,
                confidence=confidence,
                requires_approval=requires_approval if approval_required is None else approval_required,
                recommended=recommended,
                provider=provider,
                fallback_reason=str(fallback_reason) if fallback_reason else None,
                attachment_notice=attachment_notice,
            )

        suggestions: list[AISuggestionRead] = []

        if requires_approval:
            suggestions.append(
                suggestion(
                    suffix="approval-required",
                    rank=len(suggestions) + 1,
                    label="Explain supervisor review",
                    reply=(
                        "Thanks for your patience. This request needs a supervisor review before we can confirm the final resolution."
                    ),
                    action="Wait for supervisor approval before promising a refund, replacement, or account action.",
                    evidence="Current workflow state shows supervisor approval is pending.",
                    confidence="0.82",
                    approval_required=True,
                    recommended=True,
                )
            )

        if attachment_count > 0:
            suggestions.append(
                suggestion(
                    suffix="review-attachment",
                    rank=len(suggestions) + 1,
                    label="Review customer attachment",
                    reply=(
                        "Thank you for attaching the file. I’m reviewing the information you provided so I can guide you on the next step."
                    ),
                    action="Human agent reviews the uploaded attachment before choosing a resolution.",
                    evidence=f"{attachment_count} customer-visible attachment(s) are available in the conversation.",
                    confidence="0.86",
                    recommended=True,
                    approval_required=False,
                    attachment_notice="Customer attachment available for human review. AI has not inspected its contents.",
                )
            )

        if draft:
            suggestions.append(
                suggestion(
                    suffix="customer-safe-draft",
                    rank=len(suggestions) + 1,
                    label="Use customer-safe draft",
                    reply=draft,
                    action="Edit and send the customer-safe draft after human review.",
                    evidence="Generated draft was sanitized before being exposed as a suggestion.",
                    confidence="0.78",
                    recommended=not suggestions,
                )
            )

        if order is not None:
            status = getattr(order.status, "value", str(order.status))
            if "refund" in intent or "return" in intent:
                label = "Ask for refund details"
                reply = (
                    f"I found order{order_reference}. To review the refund path safely, what happened with the item or delivery?"
                )
                action = "Collect the next customer detail before applying refund or return policy."
                evidence = "Verified order context is linked; refund/return intent still needs the customer’s reason before an outcome is promised."
            elif "shipping" in intent or "delivery" in intent:
                label = "Explain order delivery context"
                reply = (
                    f"I found order{order_reference}. I’m checking the delivery context now and will use it to guide the next step."
                )
                action = "Use verified order context and shipment state before responding."
                evidence = "Verified order context is linked to a shipping or delivery issue."
            else:
                label = "Use verified order context"
                reply = (
                    f"Thanks for the details. I found order{order_reference}, and the current order status is {status.replace('_', ' ')}. I’ll use that information while reviewing the next step."
                )
                action = "Use verified order fields to respond without promising an outcome."
                evidence = "A verified order is linked to this ticket."
            suggestions.append(
                suggestion(
                    suffix="verified-order-context",
                    rank=len(suggestions) + 1,
                    label=label,
                    reply=reply,
                    action=action,
                    evidence=evidence,
                    confidence="0.74",
                    approval_required=False,
                )
            )

        if not latest_customer_message or len(latest_customer_message) < 12:
            suggestions.append(
                suggestion(
                    suffix="request-missing-detail",
                    rank=len(suggestions) + 1,
                    label="Request one missing detail",
                    reply="Could you share one more detail about what happened so I can help with the right next step?",
                    action="Ask for only the next necessary detail before resolving.",
                    evidence="The latest customer message is missing or too short to support a specific answer.",
                    confidence="0.70",
                    approval_required=False,
                )
            )

        if not suggestions:
            suggestions.append(
                suggestion(
                    suffix="acknowledge-and-review",
                    rank=1,
                    label="Acknowledge and review",
                    reply="Thanks for explaining what happened. I’m reviewing the available order and ticket details so I can guide you on the next step.",
                    action="Review the ticket, order context, and conversation before responding.",
                    evidence=f"Intent: {intent.replace('_', ' ')}; no higher-confidence specialized suggestion was available.",
                    confidence="0.64",
                    recommended=True,
                    approval_required=False,
                )
            )

        seen_replies: set[str] = set()
        distinct: list[AISuggestionRead] = []
        for item in suggestions:
            normalized = item.customer_reply.lower()
            if normalized in seen_replies:
                continue
            seen_replies.add(normalized)
            distinct.append(item)
            if len(distinct) == 3:
                break

        has_recommended = any(item.recommended for item in distinct)
        for index, item in enumerate(distinct, start=1):
            item.rank = index
            if not has_recommended:
                item.recommended = index == 1

        return distinct

    def _compute_sla(
        self, ticket: Ticket, run: AgentRun | None
    ) -> SLASummaryRead:
        if run is None:
            return SLASummaryRead()
        state = dict(run.state_json or {})
        sla_minutes = state.get("sla_minutes")
        due_at = SLAAlertService._parse_due_at(
            state.get("sla_due_at")
        ) or SLAAlertService._parse_due_at(state.get("due_at"))
        sla_state = TicketSLAService.get_ticket_sla_state(
            ticket_status=ticket.status,
            metadata=state,
        )
        return SLASummaryRead(
            sla_minutes=int(sla_minutes) if sla_minutes else None,
            due_at=due_at,
            is_breached=sla_state is not None and sla_state.value == "breached",
            is_warning=sla_state is not None and sla_state.value == "warning",
            priority=str(state.get("escalation_priority") or "normal"),
        )

    def _compute_allowed_actions(
        self,
        actor: User,
        actor_role: TenantMembershipRole,
        ticket: Ticket,
        assignment: TicketAssignment | None,
    ) -> AllowedActionsRead:
        is_supervisor = actor_role in _SUPERVISORY
        is_agent = actor_role == TenantMembershipRole.SUPPORT_AGENT
        is_assigned_agent = is_agent and ticket.assigned_to_id == actor.id
        can_transition = is_supervisor or is_assigned_agent

        valid_next = VALID_TRANSITIONS.get(ticket.status, set())

        return AllowedActionsRead(
            # Assignment
            can_assign=is_supervisor and assignment is None,
            can_reassign=is_supervisor and assignment is not None,
            can_unassign=is_supervisor and assignment is not None,
            # Notes
            can_add_internal_note=can_transition or is_supervisor,
            can_edit_own_note=can_transition or is_supervisor,
            # Approval — not in this slice
            can_approve=False,
            can_reject=False,
            # Lifecycle
            can_triage=is_supervisor and TicketStatus.TRIAGED in valid_next,
            can_start_work=can_transition and TicketStatus.IN_PROGRESS in valid_next,
            can_wait_for_customer=(
                can_transition and TicketStatus.WAITING_FOR_CUSTOMER in valid_next
            ),
            can_wait_for_approval=(
                is_supervisor and TicketStatus.WAITING_FOR_APPROVAL in valid_next
            ),
            can_resolve=can_transition and TicketStatus.RESOLVED in valid_next,
            can_close=is_supervisor and TicketStatus.CLOSED in valid_next,
            can_reopen=is_supervisor and TicketStatus.OPEN in valid_next,
            # Response sending — not in this slice
            can_send_response=False,
            can_interact_with_customer=can_transition,
            send_block_reason="Managed by response_workflow state",
        )

    @staticmethod
    def _compute_links(
        ticket: Ticket,
        approval: dict[str, Any] | None,
        run: AgentRun | None,
    ) -> WorkspaceLinksRead:
        return WorkspaceLinksRead(
            ticket_detail=f"/dashboard/tickets/{ticket.id}",
            approval_detail=(
                f"/dashboard/approvals/{approval['id']}" if approval else None
            ),
            agent_run_trace=(
                f"/dashboard/agent-runs/{run.id}" if run else None
            ),
            conversation=None,
            ticket_timeline=f"/dashboard/tickets/{ticket.id}",
        )

    @staticmethod
    def _run_dict(run: AgentRun) -> dict[str, Any]:
        return {
            "id": str(run.id),
            "status": run.status.value,
            "intent": run.intent,
            "risk_level": run.risk_level.value if run.risk_level else None,
            "confidence": str(run.confidence) if run.confidence is not None else None,
            "requires_approval": run.requires_approval,
            "created_at": run.created_at.isoformat(),
            "completed_at": (
                run.completed_at.isoformat() if run.completed_at else None
            ),
        }

    # ------------------------------------------------------------------
    # Helper: soft-fetch (returns None on any exception)
    # ------------------------------------------------------------------

    @staticmethod
    async def _try(coro_fn, *args):  # type: ignore[no-untyped-def]
        try:
            return await coro_fn(*args)
        except Exception:
            return None
