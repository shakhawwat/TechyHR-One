import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import ResourceNotFoundError
from app.models.agent_run import AgentRun
from app.models.approval_request import ApprovalRequest
from app.models.conversation import Conversation
from app.models.customer_support_memory import CustomerSupportMemory
from app.models.ticket import Ticket, TicketStatus
from app.models.ticket_assignment import TicketAssignment
from app.models.ticket_lifecycle_event import TicketLifecycleEvent
from app.services.conversation_memory import ConversationMemoryService
from app.services.customer_memory import CustomerMemoryService, UNRESOLVED_STATUSES
from app.services.memory_redaction import MemoryRedactionService


class SupportContextService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.redaction = MemoryRedactionService()

    async def build_ticket_context(self, ticket_id: uuid.UUID) -> dict[str, Any]:
        ticket = await self._get_ticket(ticket_id)
        conversation = await self._latest_conversation(ticket_id)
        summary = None
        summary_current = False
        if conversation is not None:
            summary_service = ConversationMemoryService(self.session)
            summary = await summary_service.get_current_summary(
                conversation.id,
                allow_missing=True,
            )
            if summary is not None:
                summary_current = not await summary_service.is_stale(summary)
            if summary is not None and summary_current:
                summary_current = not await self._summary_precedes_ticket_update(
                    summary,
                    ticket,
                )
        memories = await CustomerMemoryService(self.session).list_customer_memories(
            ticket.customer_id,
            min_confidence=Decimal(str(settings.support_context_memory_confidence_threshold)),
            limit=settings.support_context_max_memories,
        )
        related = await self.related_tickets(ticket_id)
        unresolved = await self.unresolved_tickets(ticket.customer_id, exclude_ticket_id=ticket.id)
        recent_resolutions = await self.recent_resolutions(ticket.customer_id)
        lifecycle = await self._latest_lifecycle(ticket_id)
        assignment = await self._active_assignment(ticket_id)
        approval = await self._latest_approval(ticket_id)
        expired_count = await self._expired_memory_count(ticket.customer_id)

        return {
            "customer_id": str(ticket.customer_id),
            "ticket_id": str(ticket.id),
            "current_ticket": self._ticket_dict(ticket),
            "current_summary": self._summary_dict(summary),
            "lifecycle_state": lifecycle.to_status if lifecycle is not None else ticket.status.value,
            "assignment_state": (
                {"status": assignment.status, "agent_profile_id": str(assignment.agent_profile_id)}
                if assignment is not None
                else None
            ),
            "approval_state": (
                {"status": approval.status.value, "approval_request_id": str(approval.id)}
                if approval is not None
                else None
            ),
            "verified_order_context": [],
            "related_tickets": related[: settings.support_context_max_related_tickets],
            "unresolved_cases": unresolved[: settings.support_context_max_unresolved_tickets],
            "recent_resolutions": recent_resolutions[
                : settings.support_context_max_recent_resolutions
            ],
            "memories": [self._memory_dict(memory) for memory in memories],
            "recurring_issue_indicators": [
                self._memory_dict(memory)
                for memory in memories
                if memory.memory_type == "recurring_issue"
            ],
            "evidence_references": [],
            "warnings": self._warnings(summary, expired_count),
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "freshness": {
                "summary_current": summary_current,
                "summary_stale_reason": (
                    None
                    if summary_current
                    else self._summary_stale_reason(summary)
                ),
                "memory_expired_count": expired_count,
            },
        }

    async def build_customer_context(self, customer_id: uuid.UUID) -> dict[str, Any]:
        memories = await CustomerMemoryService(self.session).list_customer_memories(
            customer_id,
            min_confidence=Decimal(str(settings.support_context_memory_confidence_threshold)),
            limit=settings.support_context_max_memories,
        )
        unresolved = await self.unresolved_tickets(customer_id)
        recent = await self.recent_resolutions(customer_id)
        return {
            "customer_id": str(customer_id),
            "memories": [self._memory_dict(memory) for memory in memories],
            "unresolved_cases": unresolved,
            "recent_resolutions": recent,
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }

    async def related_tickets(self, ticket_id: uuid.UUID) -> list[dict[str, Any]]:
        ticket = await self._get_ticket(ticket_id)
        since = datetime.now(timezone.utc) - timedelta(days=90)
        statement = (
            select(Ticket)
            .where(
                Ticket.customer_id == ticket.customer_id,
                Ticket.id != ticket.id,
                Ticket.created_at >= since,
            )
            .order_by(Ticket.created_at.desc())
            .limit(50)
        )
        result = await self.session.execute(statement)
        ranked = []
        for candidate in result.scalars().all():
            score = 0
            reasons = []
            if candidate.category == ticket.category:
                score += 1
                reasons.append("same_category")
            if candidate.status in UNRESOLVED_STATUSES:
                score += 2
                reasons.append("unresolved")
            if candidate.created_at >= since:
                score += 1
                reasons.append("recent")
            if candidate.subject.lower() == ticket.subject.lower():
                score += 3
                reasons.append("same_subject")
            ranked.append(
                {
                    **self._ticket_dict(candidate),
                    "score": score,
                    "reasons": reasons,
                }
            )
        return sorted(ranked, key=lambda item: item["score"], reverse=True)[
            : settings.support_context_max_related_tickets
        ]

    async def unresolved_tickets(
        self,
        customer_id: uuid.UUID,
        *,
        exclude_ticket_id: uuid.UUID | None = None,
    ) -> list[dict[str, Any]]:
        conditions = [Ticket.customer_id == customer_id, Ticket.status.in_(UNRESOLVED_STATUSES)]
        if exclude_ticket_id is not None:
            conditions.append(Ticket.id != exclude_ticket_id)
        statement = (
            select(Ticket)
            .where(*conditions)
            .order_by(Ticket.created_at.desc())
            .limit(settings.support_context_max_unresolved_tickets)
        )
        result = await self.session.execute(statement)
        return [self._ticket_dict(ticket) for ticket in result.scalars().all()]

    async def recent_resolutions(self, customer_id: uuid.UUID) -> list[dict[str, Any]]:
        since = datetime.now(timezone.utc) - timedelta(
            days=settings.recent_resolution_window_days
        )
        statement = (
            select(Ticket)
            .where(
                Ticket.customer_id == customer_id,
                Ticket.status.in_({TicketStatus.RESOLVED, TicketStatus.CLOSED}),
                Ticket.created_at >= since,
            )
            .order_by(Ticket.created_at.desc())
            .limit(settings.support_context_max_recent_resolutions)
        )
        result = await self.session.execute(statement)
        return [self._ticket_dict(ticket) for ticket in result.scalars().all()]

    async def _get_ticket(self, ticket_id: uuid.UUID) -> Ticket:
        ticket = await self.session.get(Ticket, ticket_id)
        if ticket is None:
            raise ResourceNotFoundError("Ticket not found.")
        return ticket

    async def _latest_conversation(self, ticket_id: uuid.UUID) -> Conversation | None:
        statement = (
            select(Conversation)
            .where(Conversation.ticket_id == ticket_id)
            .order_by(Conversation.created_at.desc())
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

    async def _summary_precedes_ticket_update(
        self,
        summary: Any | None,
        ticket: Ticket,
    ) -> bool:
        if summary is None:
            return True
        update_times = [
            ticket.updated_at,
        ]
        lifecycle = await self._latest_lifecycle(ticket.id)
        if lifecycle is not None:
            update_times.append(lifecycle.created_at)
        approval = await self._latest_approval(ticket.id)
        if approval is not None:
            update_times.append(approval.created_at)
            if approval.reviewed_at is not None:
                update_times.append(approval.reviewed_at)
        latest_update = max(item for item in update_times if item is not None)
        return summary.created_at < latest_update

    async def _expired_memory_count(self, customer_id: uuid.UUID) -> int:
        now = datetime.now(timezone.utc)
        statement = select(CustomerSupportMemory).where(
            CustomerSupportMemory.customer_id == customer_id,
            CustomerSupportMemory.invalidated_at.is_(None),
            CustomerSupportMemory.expires_at <= now,
        )
        result = await self.session.execute(statement)
        return len(result.scalars().all())

    @staticmethod
    def _ticket_dict(ticket: Ticket) -> dict[str, Any]:
        return {
            "ticket_id": str(ticket.id),
            "ticket_number": ticket.ticket_number,
            "subject": ticket.subject,
            "category": ticket.category.value,
            "status": ticket.status.value,
            "priority": ticket.priority.value,
            "created_at": ticket.created_at.isoformat(),
        }

    def _summary_dict(self, summary: Any | None) -> dict[str, Any] | None:
        if summary is None:
            return None
        text = self.redaction.redact_text(summary.summary_text).value
        return {
            "id": str(summary.id),
            "summary_version": summary.summary_version,
            "summary_text": str(text)[: settings.support_context_max_summary_characters],
            "customer_request_summary": summary.customer_request_summary,
            "support_response_summary": summary.support_response_summary,
            "confirmed_facts": summary.confirmed_facts_json,
            "unverified_claims": summary.unverified_claims_json,
            "open_questions": summary.open_questions,
            "recommended_next_actions": summary.recommended_next_actions_json,
            "generated_by": summary.generated_by,
            "created_at": summary.created_at.isoformat(),
            "expires_at": (
                summary.expires_at.isoformat() if summary.expires_at is not None else None
            ),
        }

    @staticmethod
    def _memory_dict(memory: CustomerSupportMemory) -> dict[str, Any]:
        return {
            "id": str(memory.id),
            "memory_type": memory.memory_type,
            "memory_key": memory.memory_key,
            "memory_value_json": memory.memory_value_json,
            "confidence": str(memory.confidence),
            "is_verified": memory.is_verified,
            "expires_at": (
                memory.expires_at.isoformat() if memory.expires_at is not None else None
            ),
        }

    @staticmethod
    def _warnings(summary: Any | None, expired_count: int) -> list[str]:
        warnings = []
        if summary is None:
            warnings.append("No current conversation summary is available.")
        if expired_count:
            warnings.append("Some customer memories are expired and excluded.")
        return warnings

    @staticmethod
    def _summary_stale_reason(summary: Any | None) -> str:
        if summary is None:
            return "missing_summary"
        return "summary_generated_before_latest_ticket_update"
