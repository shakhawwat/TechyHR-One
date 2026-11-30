import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import ResourceConflictError, ResourceNotFoundError
from app.models.agent_run import AgentRun
from app.models.approval_request import ApprovalRequest
from app.models.conversation import Conversation
from app.models.conversation_summary import ConversationSummary
from app.models.memory_evidence_reference import MemoryEvidenceReference
from app.models.memory_generation_event import MemoryGenerationEvent
from app.models.message import Message, MessageSenderType
from app.models.ticket import Ticket
from app.models.ticket_assignment import TicketAssignment
from app.models.ticket_lifecycle_event import TicketLifecycleEvent
from app.services.memory_redaction import MemoryRedactionService


class ConversationMemoryService:
    generator = "deterministic"
    generator_version = "deterministic-v1"

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.redaction = MemoryRedactionService()

    async def generate_summary(
        self,
        *,
        conversation_id: uuid.UUID,
        force: bool = False,
    ) -> ConversationSummary:
        conversation = await self._get_conversation(conversation_id)
        ticket = await self._get_ticket(conversation.ticket_id)
        current = await self.get_current_summary(conversation_id, allow_missing=True)
        messages = await self._list_messages(conversation_id)

        if current is not None and not force and not await self.is_stale(current):
            raise ResourceConflictError("Conversation summary is not stale.")

        now = datetime.now(timezone.utc)
        version = (current.summary_version + 1) if current is not None else 1
        sections = await self._build_sections(ticket=ticket, messages=messages)
        last_message = messages[-1] if messages else None
        summary = ConversationSummary(
            conversation_id=conversation.id,
            ticket_id=ticket.id,
            summary_version=version,
            summary_text=sections["summary_text"],
            customer_request_summary=sections["customer_request_summary"],
            support_response_summary=sections["support_response_summary"],
            open_questions=sections["open_questions"],
            confirmed_facts_json=sections["confirmed_facts"],
            unverified_claims_json=sections["unverified_claims"],
            recommended_next_actions_json=sections["recommended_next_actions"],
            message_count=len(messages),
            last_message_id=last_message.id if last_message is not None else None,
            last_message_created_at=(
                last_message.created_at if last_message is not None else None
            ),
            generated_by=self.generator,
            generator_version=self.generator_version,
            is_current=True,
            expires_at=now + timedelta(days=settings.conversation_summary_ttl_days),
        )

        try:
            if current is not None:
                current.is_current = False
            self.session.add(summary)
            await self.session.flush()
            for message in messages[-10:]:
                self.session.add(
                    MemoryEvidenceReference(
                        conversation_summary_id=summary.id,
                        ticket_id=ticket.id,
                        conversation_id=conversation.id,
                        message_id=message.id,
                        evidence_type=(
                            "customer_message"
                            if message.sender_type == MessageSenderType.CUSTOMER
                            else "staff_message"
                        ),
                        evidence_label="Message included in summary window.",
                    )
                )
            self.session.add(
                MemoryEvidenceReference(
                    conversation_summary_id=summary.id,
                    ticket_id=ticket.id,
                    conversation_id=conversation.id,
                    evidence_type="ticket",
                    evidence_label="Ticket lifecycle and category context.",
                )
            )
            await self._record_event(
                customer_id=ticket.customer_id,
                conversation_id=conversation.id,
                ticket_id=ticket.id,
                event_type=(
                    "conversation_summary_refreshed"
                    if current is not None
                    else "conversation_summary_generated"
                ),
                input_message_count=len(messages),
                summaries_created=1,
                redactions_applied=sections["redactions_applied"],
                metadata_json={"summary_version": version},
            )
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise

        refreshed = await self.get_current_summary(conversation_id)
        if refreshed is None:
            raise ResourceNotFoundError("Summary not found.")
        return refreshed

    async def refresh_summary(self, conversation_id: uuid.UUID) -> ConversationSummary:
        return await self.generate_summary(conversation_id=conversation_id, force=True)

    async def get_current_summary(
        self,
        conversation_id: uuid.UUID,
        *,
        allow_missing: bool = False,
    ) -> ConversationSummary | None:
        statement = (
            select(ConversationSummary)
            .where(
                ConversationSummary.conversation_id == conversation_id,
                ConversationSummary.is_current.is_(True),
                ConversationSummary.invalidated_at.is_(None),
            )
            .execution_options(populate_existing=True)
        )
        result = await self.session.execute(statement)
        summary = result.scalar_one_or_none()
        if summary is None and not allow_missing:
            raise ResourceNotFoundError("Summary not found.")
        return summary

    async def list_summary_history(
        self,
        conversation_id: uuid.UUID,
    ) -> list[ConversationSummary]:
        await self._get_conversation(conversation_id)
        statement = (
            select(ConversationSummary)
            .where(ConversationSummary.conversation_id == conversation_id)
            .order_by(ConversationSummary.summary_version.desc())
        )
        result = await self.session.execute(statement)
        return list(result.scalars().all())

    async def invalidate_summary(
        self,
        *,
        conversation_id: uuid.UUID,
        reason: str,
    ) -> ConversationSummary:
        summary = await self.get_current_summary(conversation_id)
        if summary is None:
            raise ResourceNotFoundError("Summary not found.")
        ticket = await self._get_ticket(summary.ticket_id)
        summary.is_current = False
        summary.invalidated_at = datetime.now(timezone.utc)
        summary.invalidation_reason = reason
        await self._record_event(
            customer_id=ticket.customer_id,
            conversation_id=conversation_id,
            ticket_id=ticket.id,
            event_type="conversation_summary_refreshed",
            input_message_count=summary.message_count,
            metadata_json={"invalidation_reason": reason},
        )
        await self.session.commit()
        return summary

    async def mark_summary_stale(
        self,
        *,
        ticket_id: uuid.UUID,
        reason: str,
    ) -> None:
        """Mark the latest current summary for a ticket stale in-session.

        This is a no-op when no conversation or current summary exists.
        Unlike ``invalidate_summary()``, this helper does not commit or create
        generation events, so callers can keep related mutations in one
        transaction.
        """
        conversations = await self._list_ticket_conversations(ticket_id)
        conversation = conversations[-1] if conversations else None
        if conversation is None:
            return

        statement = (
            select(ConversationSummary)
            .where(
                ConversationSummary.conversation_id == conversation.id,
                ConversationSummary.is_current.is_(True),
            )
            .order_by(ConversationSummary.created_at.desc())
            .limit(1)
        )
        result = await self.session.execute(statement)
        summary = result.scalars().first()
        if summary is None:
            return

        summary.is_current = False
        summary.invalidated_at = datetime.now(timezone.utc)
        summary.invalidation_reason = reason

    async def summarize_closed_ticket(self, ticket_id: uuid.UUID) -> list[ConversationSummary]:
        conversations = await self._list_ticket_conversations(ticket_id)
        return [
            await self.generate_summary(conversation_id=conversation.id, force=True)
            for conversation in conversations
        ]

    async def is_stale(self, summary: ConversationSummary) -> bool:
        if summary.invalidated_at is not None or not summary.is_current:
            return True
        now = datetime.now(timezone.utc)
        if summary.expires_at is not None and summary.expires_at <= now:
            return True
        messages = await self._list_messages(summary.conversation_id)
        if len(messages) != summary.message_count:
            return True
        if not messages:
            return False
        last = messages[-1]
        return (
            summary.last_message_id != last.id
            or summary.last_message_created_at != last.created_at
        )

    async def _build_sections(
        self,
        *,
        ticket: Ticket,
        messages: list[Message],
    ) -> dict[str, Any]:
        customer_messages = [
            message for message in messages if message.sender_type == MessageSenderType.CUSTOMER
        ]
        support_messages = [
            message
            for message in messages
            if message.sender_type
            in {MessageSenderType.SUPPORT_AGENT, MessageSenderType.AI_AGENT}
        ]
        redactions = 0
        latest_customer = customer_messages[-1].content if customer_messages else ticket.subject
        latest_support = support_messages[-1].content if support_messages else ""
        customer_result = self.redaction.redact_text(self._shorten(latest_customer))
        support_result = self.redaction.redact_text(self._shorten(latest_support))
        redactions += customer_result.redaction_count + support_result.redaction_count
        confirmed = await self._confirmed_facts(ticket)
        unverified = [
            {"claim": self.redaction.redact_text(self._shorten(message.content)).value}
            for message in customer_messages[-5:]
        ]
        redactions += sum(
            self.redaction.redact_text(self._shorten(message.content)).redaction_count
            for message in customer_messages[-5:]
        )
        open_questions = []
        lowered = latest_customer.lower()
        if "?" in latest_customer or "need" in lowered or "where" in lowered:
            open_questions.append({"question": "Customer request requires staff review."})
        if ticket.status.value in {"waiting_for_customer", "waiting_for_approval"}:
            open_questions.append({"question": f"Ticket is {ticket.status.value}."})
        actions = self._next_actions(ticket)
        summary_text = (
            f"Customer requested: {customer_result.value}\n"
            f"Support response: {support_result.value or 'No support response yet.'}\n"
            f"Ticket status: {ticket.status.value}."
        )
        return {
            "summary_text": summary_text,
            "customer_request_summary": str(customer_result.value),
            "support_response_summary": str(
                support_result.value or "No support response yet."
            ),
            "confirmed_facts": confirmed,
            "unverified_claims": unverified,
            "open_questions": open_questions,
            "recommended_next_actions": actions,
            "redactions_applied": redactions,
        }

    async def _confirmed_facts(self, ticket: Ticket) -> list[dict[str, Any]]:
        facts: list[dict[str, Any]] = [
            {"type": "ticket_status", "value": ticket.status.value},
            {"type": "ticket_category", "value": ticket.category.value},
            {"type": "ticket_priority", "value": ticket.priority.value},
        ]
        assignment = await self._active_assignment(ticket.id)
        if assignment is not None:
            facts.append({"type": "assignment_state", "value": assignment.status})
        approval = await self._latest_approval(ticket.id)
        if approval is not None:
            facts.append({"type": "approval_status", "value": approval.status.value})
        lifecycle = await self._latest_lifecycle(ticket.id)
        if lifecycle is not None:
            facts.append({"type": "lifecycle_status", "value": lifecycle.to_status})
        return facts

    @staticmethod
    def _next_actions(ticket: Ticket) -> list[dict[str, str]]:
        if ticket.status.value == "waiting_for_approval":
            return [{"action": "wait_for_approval"}]
        if ticket.status.value == "waiting_for_customer":
            return [{"action": "wait_for_customer"}]
        if ticket.status.value in {"open", "triaged"}:
            return [{"action": "staff_review"}]
        return [{"action": "continue_support"}]

    async def _record_event(
        self,
        *,
        customer_id: uuid.UUID,
        event_type: str,
        input_message_count: int = 0,
        summaries_created: int = 0,
        memories_created: int = 0,
        memories_invalidated: int = 0,
        redactions_applied: int = 0,
        conversation_id: uuid.UUID | None = None,
        ticket_id: uuid.UUID | None = None,
        metadata_json: dict[str, Any] | None = None,
    ) -> None:
        self.session.add(
            MemoryGenerationEvent(
                customer_id=customer_id,
                conversation_id=conversation_id,
                ticket_id=ticket_id,
                event_type=event_type,
                generator=self.generator,
                generator_version=self.generator_version,
                input_message_count=input_message_count,
                summaries_created=summaries_created,
                memories_created=memories_created,
                memories_invalidated=memories_invalidated,
                redactions_applied=redactions_applied,
                metadata_json=metadata_json or {},
            )
        )
        await self.session.flush()

    async def _get_conversation(self, conversation_id: uuid.UUID) -> Conversation:
        conversation = await self.session.get(Conversation, conversation_id)
        if conversation is None:
            raise ResourceNotFoundError("Conversation not found.")
        return conversation

    async def _get_ticket(self, ticket_id: uuid.UUID) -> Ticket:
        ticket = await self.session.get(Ticket, ticket_id)
        if ticket is None:
            raise ResourceNotFoundError("Ticket not found.")
        return ticket

    async def _list_messages(self, conversation_id: uuid.UUID) -> list[Message]:
        statement = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.asc())
            .limit(100)
        )
        result = await self.session.execute(statement)
        return list(result.scalars().all())

    async def _list_ticket_conversations(self, ticket_id: uuid.UUID) -> list[Conversation]:
        statement = select(Conversation).where(Conversation.ticket_id == ticket_id)
        result = await self.session.execute(statement)
        return list(result.scalars().all())

    async def _active_assignment(self, ticket_id: uuid.UUID) -> TicketAssignment | None:
        statement = select(TicketAssignment).where(
            TicketAssignment.ticket_id == ticket_id,
            TicketAssignment.status == "active",
        )
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def _latest_approval(self, ticket_id: uuid.UUID) -> ApprovalRequest | None:
        statement = (
            select(ApprovalRequest)
            .join(AgentRun, ApprovalRequest.agent_run_id == AgentRun.id)
            .where(AgentRun.ticket_id == ticket_id)
            .order_by(ApprovalRequest.created_at.desc())
            .limit(1)
        )
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def _latest_lifecycle(self, ticket_id: uuid.UUID) -> TicketLifecycleEvent | None:
        statement = (
            select(TicketLifecycleEvent)
            .where(TicketLifecycleEvent.ticket_id == ticket_id)
            .order_by(TicketLifecycleEvent.created_at.desc())
            .limit(1)
        )
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    @staticmethod
    def _shorten(value: str, limit: int = 500) -> str:
        normalized = " ".join(value.split())
        return normalized[:limit]
