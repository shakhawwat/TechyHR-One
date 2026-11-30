import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import BusinessRuleError, ResourceNotFoundError
from app.models.conversation import Conversation
from app.models.customer import Customer
from app.models.customer_support_memory import CustomerSupportMemory
from app.models.memory_evidence_reference import MemoryEvidenceReference
from app.models.memory_generation_event import MemoryGenerationEvent
from app.models.message import Message, MessageSenderType
from app.models.ticket import Ticket, TicketStatus
from app.services.memory_redaction import MemoryRedactionService


UNRESOLVED_STATUSES = {
    TicketStatus.OPEN,
    TicketStatus.TRIAGED,
    TicketStatus.ASSIGNED,
    TicketStatus.IN_PROGRESS,
    TicketStatus.WAITING_FOR_CUSTOMER,
    TicketStatus.WAITING_FOR_APPROVAL,
}


@dataclass(frozen=True)
class MemoryExtractionResult:
    memories_created: int
    memories_invalidated: int
    redactions_applied: int


class CustomerMemoryService:
    generator = "deterministic"
    generator_version = "deterministic-v1"

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.redaction = MemoryRedactionService()

    async def extract_memories(self, customer_id: uuid.UUID) -> MemoryExtractionResult:
        customer = await self._get_customer(customer_id)
        messages = await self._recent_customer_messages(customer_id)
        created = 0
        invalidated = 0
        redactions = 0

        try:
            for message in messages:
                for candidate in self._preference_candidates(message):
                    result = await self.upsert_memory(
                        customer_id=customer.id,
                        source_type="customer_message",
                        source_id=message.id,
                        evidence={
                            "ticket_id": candidate["ticket_id"],
                            "conversation_id": message.conversation_id,
                            "message_id": message.id,
                            "evidence_type": "customer_message",
                            "evidence_label": "Explicit customer preference.",
                        },
                        **candidate["memory"],
                    )
                    created += int(result[0])
                    invalidated += result[1]
                    redactions += result[2]

            language = self._infer_language(messages)
            if language is not None:
                result = await self.upsert_memory(
                    customer_id=customer.id,
                    memory_type="language_preference",
                    memory_key="preferred_support_language",
                    memory_value_json={"language": language, "source": "detected"},
                    confidence=Decimal("0.72"),
                    source_type="customer_message",
                    source_id=messages[-1].id,
                    is_verified=False,
                    ttl_days=settings.customer_memory_default_ttl_days,
                    evidence={
                        "ticket_id": await self._ticket_id_for_message(messages[-1]),
                        "conversation_id": messages[-1].conversation_id,
                        "message_id": messages[-1].id,
                        "evidence_type": "customer_message",
                        "evidence_label": "Repeated language signal.",
                    },
                )
                created += int(result[0])
                invalidated += result[1]
                redactions += result[2]

            for memory in await self.detect_recurring_issues(customer_id):
                result = await self.upsert_memory(
                    customer_id=customer.id,
                    memory_type="recurring_issue",
                    memory_key=f"recurring_issue:{memory['category']}",
                    memory_value_json=memory,
                    confidence=Decimal("0.82"),
                    source_type="ticket",
                    source_id=uuid.UUID(memory["source_ticket_id"]),
                    is_verified=False,
                    ttl_days=settings.customer_memory_default_ttl_days,
                    evidence={
                        "ticket_id": uuid.UUID(memory["source_ticket_id"]),
                        "evidence_type": "ticket",
                        "evidence_label": "Repeated ticket category pattern.",
                    },
                )
                created += int(result[0])
                invalidated += result[1]
                redactions += result[2]

            self.session.add(
                MemoryGenerationEvent(
                    customer_id=customer.id,
                    event_type="customer_memory_extracted",
                    generator=self.generator,
                    generator_version=self.generator_version,
                    input_message_count=len(messages),
                    memories_created=created,
                    memories_invalidated=invalidated,
                    redactions_applied=redactions,
                    metadata_json={"source": "deterministic_extraction"},
                )
            )
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise

        return MemoryExtractionResult(
            memories_created=created,
            memories_invalidated=invalidated,
            redactions_applied=redactions,
        )

    async def upsert_memory(
        self,
        *,
        customer_id: uuid.UUID,
        memory_type: str,
        memory_key: str,
        memory_value_json: dict[str, Any],
        confidence: Decimal,
        source_type: str,
        source_id: uuid.UUID,
        is_verified: bool,
        ttl_days: int,
        evidence: dict[str, Any],
    ) -> tuple[bool, int, int]:
        if not evidence:
            raise BusinessRuleError("Memory requires evidence reference.")
        sanitized = self.redaction.validate_memory_value(
            memory_type=memory_type,
            memory_key=memory_key,
            memory_value=memory_value_json,
        )
        active = await self._active_memory(customer_id, memory_type, memory_key)
        if active is not None:
            if active.memory_value_json == sanitized.value and active.is_verified == is_verified:
                return False, 0, sanitized.redaction_count
            if is_verified or not active.is_verified:
                active.invalidated_at = datetime.now(timezone.utc)
                active.invalidation_reason = "Superseded by newer memory."
                invalidated = 1
            else:
                return False, 0, sanitized.redaction_count
        else:
            invalidated = 0

        now = datetime.now(timezone.utc)
        memory = CustomerSupportMemory(
            customer_id=customer_id,
            memory_type=memory_type,
            memory_key=memory_key,
            memory_value_json=sanitized.value,
            confidence=confidence,
            source_type=source_type,
            source_id=source_id,
            is_verified=is_verified,
            valid_from=now,
            expires_at=now + timedelta(days=ttl_days),
        )
        self.session.add(memory)
        await self.session.flush()
        self.session.add(
            MemoryEvidenceReference(
                memory_id=memory.id,
                ticket_id=evidence.get("ticket_id"),
                conversation_id=evidence.get("conversation_id"),
                message_id=evidence.get("message_id"),
                agent_run_id=evidence.get("agent_run_id"),
                approval_request_id=evidence.get("approval_request_id"),
                evidence_type=evidence["evidence_type"],
                evidence_label=evidence.get("evidence_label"),
            )
        )
        await self.session.flush()
        return True, invalidated, sanitized.redaction_count

    async def invalidate_memory(
        self,
        *,
        customer_id: uuid.UUID,
        memory_id: uuid.UUID,
        reason: str,
    ) -> CustomerSupportMemory:
        memory = await self.session.get(CustomerSupportMemory, memory_id)
        if memory is None or memory.customer_id != customer_id:
            raise ResourceNotFoundError("Memory not found.")
        memory.invalidated_at = datetime.now(timezone.utc)
        memory.invalidation_reason = reason
        self.session.add(
            MemoryGenerationEvent(
                customer_id=customer_id,
                event_type="customer_memory_invalidated",
                generator="manual",
                generator_version=self.generator_version,
                memories_invalidated=1,
                metadata_json={"reason": reason, "memory_id": str(memory_id)},
            )
        )
        await self.session.commit()
        return memory

    async def list_customer_memories(
        self,
        customer_id: uuid.UUID,
        *,
        include_inactive: bool = False,
        min_confidence: Decimal | None = None,
        limit: int = 100,
    ) -> list[CustomerSupportMemory]:
        await self._get_customer(customer_id)
        now = datetime.now(timezone.utc)
        conditions = [CustomerSupportMemory.customer_id == customer_id]
        if not include_inactive:
            conditions.extend(
                [
                    CustomerSupportMemory.invalidated_at.is_(None),
                    (CustomerSupportMemory.expires_at.is_(None))
                    | (CustomerSupportMemory.expires_at > now),
                ]
            )
        if min_confidence is not None:
            conditions.append(CustomerSupportMemory.confidence >= min_confidence)
        statement = (
            select(CustomerSupportMemory)
            .where(*conditions)
            .order_by(CustomerSupportMemory.created_at.desc())
            .limit(min(limit, 100))
        )
        result = await self.session.execute(statement)
        return list(result.scalars().all())

    async def detect_recurring_issues(self, customer_id: uuid.UUID) -> list[dict[str, Any]]:
        since = datetime.now(timezone.utc) - timedelta(
            days=settings.recurring_issue_window_days
        )
        tickets = await self._customer_tickets(customer_id, since=since)
        by_category: dict[str, list[Ticket]] = {}
        for ticket in tickets:
            by_category.setdefault(ticket.category.value, []).append(ticket)
        recurring = []
        for category, grouped in by_category.items():
            if len(grouped) >= 2:
                latest = sorted(grouped, key=lambda item: item.created_at)[-1]
                recurring.append(
                    {
                        "category": category,
                        "ticket_count": len(grouped),
                        "source_ticket_id": str(latest.id),
                    }
                )
        return recurring

    async def detect_unresolved_cases(self, customer_id: uuid.UUID) -> list[Ticket]:
        tickets = await self._customer_tickets(customer_id)
        return [ticket for ticket in tickets if ticket.status in UNRESOLVED_STATUSES]

    async def detect_recent_resolutions(self, customer_id: uuid.UUID) -> list[Ticket]:
        since = datetime.now(timezone.utc) - timedelta(
            days=settings.recent_resolution_window_days
        )
        tickets = await self._customer_tickets(customer_id, since=since)
        return [
            ticket
            for ticket in tickets
            if ticket.status in {TicketStatus.RESOLVED, TicketStatus.CLOSED}
        ]

    async def build_customer_history(self, customer_id: uuid.UUID) -> dict[str, Any]:
        memories = await self.list_customer_memories(customer_id)
        unresolved = await self.detect_unresolved_cases(customer_id)
        recent = await self.detect_recent_resolutions(customer_id)
        return {
            "memories": memories,
            "unresolved_cases": unresolved,
            "recent_resolutions": recent,
        }

    def _preference_candidates(self, message: Message) -> list[dict[str, Any]]:
        text = message.content.lower()
        candidates: list[dict[str, Any]] = []
        ticket_id = None
        if "bangla" in text or "bengali" in text:
            candidates.append(
                self._language_candidate(message, "Bangla", verified=True)
            )
        elif "english" in text:
            candidates.append(
                self._language_candidate(message, "English", verified=True)
            )
        if re.search(r"\b(?:email me|contact me by email|use email)\b", text):
            candidates.append(
                {
                    "ticket_id": ticket_id,
                    "memory": {
                        "memory_type": "communication_preference",
                        "memory_key": "preferred_contact_channel",
                        "memory_value_json": {"channel": "email"},
                        "confidence": Decimal("1.00"),
                        "is_verified": True,
                        "ttl_days": settings.customer_memory_preference_ttl_days,
                    },
                }
            )
        if re.search(r"\b(?:do not call|don't call|no phone calls)\b", text):
            candidates.append(
                {
                    "ticket_id": ticket_id,
                    "memory": {
                        "memory_type": "communication_preference",
                        "memory_key": "do_not_call",
                        "memory_value_json": {"do_not_call": True},
                        "confidence": Decimal("1.00"),
                        "is_verified": True,
                        "ttl_days": settings.customer_memory_preference_ttl_days,
                    },
                }
            )
        return candidates

    def _language_candidate(
        self,
        message: Message,
        language: str,
        *,
        verified: bool,
    ) -> dict[str, Any]:
        _ = message
        return {
            "ticket_id": None,
            "memory": {
                "memory_type": "language_preference",
                "memory_key": "preferred_support_language",
                "memory_value_json": {"language": language},
                "confidence": Decimal("1.00") if verified else Decimal("0.72"),
                "is_verified": verified,
                "ttl_days": settings.customer_memory_preference_ttl_days,
            },
        }

    @staticmethod
    def _infer_language(messages: list[Message]) -> str | None:
        recent = " ".join(message.content.lower() for message in messages[-5:])
        if len(re.findall(r"\b(ami|amar|dhonnobad|bangla)\b", recent)) >= 2:
            return "Bangla"
        return None

    async def _active_memory(
        self,
        customer_id: uuid.UUID,
        memory_type: str,
        memory_key: str,
    ) -> CustomerSupportMemory | None:
        statement = select(CustomerSupportMemory).where(
            CustomerSupportMemory.customer_id == customer_id,
            CustomerSupportMemory.memory_type == memory_type,
            CustomerSupportMemory.memory_key == memory_key,
            CustomerSupportMemory.invalidated_at.is_(None),
        )
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def _get_customer(self, customer_id: uuid.UUID) -> Customer:
        customer = await self.session.get(Customer, customer_id)
        if customer is None:
            raise ResourceNotFoundError("Customer not found.")
        return customer

    async def _recent_customer_messages(self, customer_id: uuid.UUID) -> list[Message]:
        statement = (
            select(Message)
            .join(Conversation, Message.conversation_id == Conversation.id)
            .join(Ticket, Conversation.ticket_id == Ticket.id)
            .where(
                Ticket.customer_id == customer_id,
                Message.sender_type == MessageSenderType.CUSTOMER,
            )
            .order_by(desc(Message.created_at))
            .limit(100)
        )
        result = await self.session.execute(statement)
        return list(reversed(result.scalars().all()))

    async def _ticket_id_for_message(self, message: Message) -> uuid.UUID | None:
        statement = select(Conversation.ticket_id).where(
            Conversation.id == message.conversation_id
        )
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def _customer_tickets(
        self,
        customer_id: uuid.UUID,
        *,
        since: datetime | None = None,
    ) -> list[Ticket]:
        conditions = [Ticket.customer_id == customer_id]
        if since is not None:
            conditions.append(Ticket.created_at >= since)
        statement = (
            select(Ticket)
            .where(*conditions)
            .order_by(Ticket.created_at.desc())
            .limit(100)
        )
        result = await self.session.execute(statement)
        return list(result.scalars().all())
