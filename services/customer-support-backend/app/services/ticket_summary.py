from __future__ import annotations

import hashlib
import json
import logging
import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.exceptions import ResourceNotFoundError
from app.models.agent_run import AgentRun
from app.models.approval_request import ApprovalRequest
from app.models.conversation import Conversation
from app.models.conversation_summary import ConversationSummary
from app.models.message import Message, MessageSenderType
from app.models.order import Order
from app.models.ticket import Ticket, TicketStatus
from app.models.ticket_assignment import TicketAssignment
from app.models.ticket_summary_snapshot import TicketSummarySnapshot


logger = logging.getLogger(__name__)

SUMMARY_TYPES = ("customer", "internal")
INTERNAL_FORBIDDEN = (
    "risk score",
    "risk_level",
    "fraud",
    "queue score",
    "confidence",
    "model",
    "provider",
    "prompt",
    "workflow",
    "agent run",
    "internal note",
    "policy id",
)
UNSUPPORTED_PROMISES = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"\bwe will (monitor|follow up|contact|verify|investigate)\b",
        r"\brefund (has been|was) (completed|issued|processed)\b",
        r"\breplacement (has been|was) (shipped|sent)\b",
        r"\border (has been|was) cancelled\b",
    )
)


@dataclass(frozen=True)
class SummaryCandidate:
    text: str
    provider: str
    model_name: str
    prompt_version: str
    used_fallback: bool
    validation_violations: tuple[str, ...] = ()


class TicketSummaryValidator:
    def validate_customer(self, text: str, context: dict[str, Any]) -> tuple[bool, list[str]]:
        violations: list[str] = []
        lowered = text.lower()
        for marker in INTERNAL_FORBIDDEN:
            if marker in lowered:
                violations.append(f"internal_marker:{marker}")
        for pattern in UNSUPPORTED_PROMISES:
            if pattern.search(text):
                violations.append(f"unsupported_promise:{pattern.pattern}")
        if len([s for s in re.split(r"[.!?]+", text) if s.strip()]) > 3:
            violations.append("too_many_sentences")
        if "verified" in lowered and not context.get("order_verified"):
            violations.append("false_verification_claim")
        return not violations, violations

    def validate_internal(self, text: str, context: dict[str, Any]) -> tuple[bool, list[str]]:
        violations: list[str] = []
        lowered = text.lower()
        if "order: verified" in lowered and not context.get("order_verified"):
            violations.append("false_verification_claim")
        if "approved" in lowered and context.get("approval_status") not in {"approved"}:
            violations.append("false_approval_claim")
        for pattern in UNSUPPORTED_PROMISES:
            if pattern.search(text):
                violations.append(f"unsupported_completed_action:{pattern.pattern}")
        return not violations, violations


class TicketSummaryService:
    fallback_provider = "deterministic"
    fallback_model_name = "deterministic-rules"
    fallback_prompt_version = "ticket-summary-rules-v1"
    llm_prompt_version = "ticket-summary-v1"

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.validator = TicketSummaryValidator()

    async def refresh_ticket_summaries(
        self,
        ticket_id: uuid.UUID,
        *,
        force: bool = False,
        reason: str = "manual_refresh",
        commit: bool = True,
    ) -> dict[str, TicketSummarySnapshot]:
        ticket = await self._get_ticket(ticket_id)
        context = await self._build_context(ticket)
        source_version = self._source_version(context)
        existing = {
            summary.summary_type: summary
            for summary in await self._current_snapshots(ticket.id)
        }
        if not force and all(
            existing.get(summary_type) is not None
            and existing[summary_type].source_version == source_version
            for summary_type in SUMMARY_TYPES
        ):
            return existing

        generated: dict[str, TicketSummarySnapshot] = {}
        for summary_type in SUMMARY_TYPES:
            current = existing.get(summary_type)
            if current is not None and current.source_version == source_version and not force:
                generated[summary_type] = current
                continue
            candidate = await self._generate_candidate(
                summary_type=summary_type,
                context=context,
            )
            is_valid, violations = self._validate(summary_type, candidate.text, context)
            if not is_valid:
                fallback = self._deterministic_candidate(
                    summary_type=summary_type,
                    context=context,
                    validation_violations=tuple(violations),
                )
                fallback_valid, fallback_violations = self._validate(
                    summary_type,
                    fallback.text,
                    context,
                )
                if not fallback_valid:
                    await self._record_failed_validation(
                        ticket=ticket,
                        summary_type=summary_type,
                        current=current,
                        source_version=source_version,
                        context=context,
                        violations=fallback_violations,
                    )
                    if current is not None:
                        generated[summary_type] = current
                    continue
                candidate = fallback
                violations = list(fallback.validation_violations)

            snapshot = await self._store_snapshot(
                ticket=ticket,
                summary_type=summary_type,
                text=candidate.text,
                source_version=source_version,
                provider=candidate.provider,
                model_name=candidate.model_name,
                prompt_version=candidate.prompt_version,
                used_fallback=candidate.used_fallback,
                validation_violations=violations,
                context=context,
                previous=current,
                reason=reason,
            )
            generated[summary_type] = snapshot

        if "customer" in generated:
            ticket.customer_facing_summary = generated["customer"].summary_text
        if "internal" in generated:
            ticket.internal_ai_summary = generated["internal"].summary_text
        if commit:
            await self.session.commit()
        return generated

    async def mark_stale(
        self,
        *,
        ticket_id: uuid.UUID,
        reason: str,
        commit: bool = False,
    ) -> None:
        now = datetime.now(timezone.utc)
        for snapshot in await self._current_snapshots(ticket_id):
            snapshot.is_current = False
            snapshot.stale_reason = reason
            snapshot.invalidated_at = now
        if commit:
            await self.session.commit()

    async def safe_refresh_after_mutation(
        self,
        ticket_id: uuid.UUID,
        *,
        reason: str,
    ) -> None:
        try:
            await self.mark_stale(ticket_id=ticket_id, reason=reason, commit=False)
            await self.refresh_ticket_summaries(
                ticket_id,
                force=True,
                reason=reason,
                commit=False,
            )
        except Exception:
            logger.exception("Ticket summary refresh failed; ticket operation continues.")

    async def _generate_candidate(
        self,
        *,
        summary_type: str,
        context: dict[str, Any],
    ) -> SummaryCandidate:
        fallback = self._deterministic_candidate(summary_type=summary_type, context=context)
        if not settings.llm_draft_enabled:
            return fallback
        try:
            text = await self._ollama_summary(summary_type=summary_type, context=context)
            return SummaryCandidate(
                text=text,
                provider="ollama",
                model_name=settings.ollama_chat_model,
                prompt_version=self.llm_prompt_version,
                used_fallback=False,
            )
        except Exception:
            logger.exception("LLM ticket summary failed; using deterministic fallback.")
            return fallback

    async def _ollama_summary(self, *, summary_type: str, context: dict[str, Any]) -> str:
        system = (
            "Write a concise support ticket summary using only supplied JSON facts. "
            "Never expose internal scoring, model/provider details, hidden policy IDs, "
            "or unsupported promises. Return only the summary text."
        )
        if summary_type == "internal":
            system += " Use short operational lines for human support staff."
        else:
            system += " Use 1-3 customer-safe sentences."
        payload = {
            "model": settings.ollama_chat_model,
            "stream": False,
            "keep_alive": settings.ollama_keep_alive,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": json.dumps(context, default=str)[:6000]},
            ],
            "options": {"temperature": settings.llm_temperature},
        }
        async with httpx.AsyncClient(timeout=settings.ollama_timeout_seconds) as client:
            response = await client.post(
                f"{settings.ollama_base_url.rstrip('/')}/api/chat",
                json=payload,
            )
            response.raise_for_status()
        content = str(response.json().get("message", {}).get("content", "")).strip()
        if not content:
            raise RuntimeError("Ollama returned an empty summary.")
        return content

    def _deterministic_candidate(
        self,
        *,
        summary_type: str,
        context: dict[str, Any],
        validation_violations: tuple[str, ...] = (),
    ) -> SummaryCandidate:
        if summary_type == "customer":
            text = self._customer_summary(context)
        else:
            text = self._internal_summary(context)
        return SummaryCandidate(
            text=text,
            provider=self.fallback_provider,
            model_name=self.fallback_model_name,
            prompt_version=self.fallback_prompt_version,
            used_fallback=True,
            validation_violations=validation_violations,
        )

    def _customer_summary(self, context: dict[str, Any]) -> str:
        subject = context["subject"]
        category = str(context["category"]).replace("_", " ")
        status = str(context["status"]).replace("_", " ")
        pieces = [f"Your request concerns {subject} ({category})."]
        if context.get("order_verified"):
            pieces.append("We have verified the related order in SupportOps records.")
        elif context.get("order_number"):
            pieces.append("The related order is recorded but still needs verification.")
        pieces.append(f"The ticket is currently {status}.")
        return " ".join(pieces)[:700]

    def _internal_summary(self, context: dict[str, Any]) -> str:
        lines = [
            f"Intent: {context['subject']}",
            f"Category: {context['category']}",
            f"Status: {context['status']}",
            f"Priority: {context['priority']}",
            f"Order: {'Verified' if context.get('order_verified') else 'Not verified'}",
            f"Issue: {context.get('latest_customer_message') or context.get('description') or context['subject']}",
            f"Requested resolution: {context.get('requested_resolution') or 'Not specified'}",
            f"Queue: {context.get('queue_name') or 'Not assigned'}",
            f"Approval: {context.get('approval_status') or 'None'}",
            f"Open question: {context.get('open_question') or 'None identified'}",
            f"Next action: {context.get('next_action') or 'Review the ticket context and respond to the customer.'}",
        ]
        if context.get("conversation_summary"):
            lines.insert(5, f"Conversation: {context['conversation_summary']}")
        return "\n".join(line[:500] for line in lines)[:3000]

    def _validate(
        self,
        summary_type: str,
        text: str,
        context: dict[str, Any],
    ) -> tuple[bool, list[str]]:
        if summary_type == "customer":
            return self.validator.validate_customer(text, context)
        return self.validator.validate_internal(text, context)

    async def _store_snapshot(
        self,
        *,
        ticket: Ticket,
        summary_type: str,
        text: str,
        source_version: str,
        provider: str,
        model_name: str,
        prompt_version: str,
        used_fallback: bool,
        validation_violations: list[str],
        context: dict[str, Any],
        previous: TicketSummarySnapshot | None,
        reason: str,
    ) -> TicketSummarySnapshot:
        if previous is not None:
            previous.is_current = False
            previous.stale_reason = reason
            previous.invalidated_at = datetime.now(timezone.utc)
        version = (previous.summary_version + 1) if previous is not None else 1
        snapshot = TicketSummarySnapshot(
            ticket_id=ticket.id,
            summary_type=summary_type,
            summary_version=version,
            summary_text=text,
            source_version=source_version,
            provider=provider,
            model_name=model_name,
            prompt_version=prompt_version,
            used_fallback=used_fallback,
            validation_result="passed",
            validation_violations=validation_violations,
            is_current=True,
            context_json=self._snapshot_context(context),
        )
        self.session.add(snapshot)
        await self.session.flush()
        return snapshot

    async def _record_failed_validation(
        self,
        *,
        ticket: Ticket,
        summary_type: str,
        current: TicketSummarySnapshot | None,
        source_version: str,
        context: dict[str, Any],
        violations: list[str],
    ) -> None:
        version = (current.summary_version + 1) if current is not None else 1
        self.session.add(
            TicketSummarySnapshot(
                ticket_id=ticket.id,
                summary_type=summary_type,
                summary_version=version,
                summary_text=current.summary_text if current else "",
                source_version=source_version,
                provider=self.fallback_provider,
                model_name=self.fallback_model_name,
                prompt_version=self.fallback_prompt_version,
                used_fallback=True,
                validation_result="failed",
                validation_violations=violations,
                is_current=False,
                stale_reason="validation_failed",
                invalidated_at=datetime.now(timezone.utc),
                context_json=self._snapshot_context(context),
            )
        )
        await self.session.flush()

    async def _build_context(self, ticket: Ticket) -> dict[str, Any]:
        conversation = await self._latest_conversation(ticket.id)
        messages = await self._recent_messages(conversation.id) if conversation else []
        customer_messages = [
            message for message in messages if message.sender_type == MessageSenderType.CUSTOMER
        ]
        latest_customer_message = customer_messages[-1].content if customer_messages else None
        order = await self.session.get(Order, ticket.order_id) if ticket.order_id else None
        assignment = await self._active_assignment(ticket.id)
        approval = await self._latest_approval(ticket.id)
        run = await self._latest_run(ticket.id)
        conv_summary = await self._current_conversation_summary(conversation.id) if conversation else None
        queue_name = getattr(getattr(assignment, "queue", None), "name", None)
        if queue_name is None and assignment is not None:
            await self.session.refresh(assignment, ["queue"])
            queue_name = assignment.queue.name if assignment.queue else None
        return {
            "ticket_id": str(ticket.id),
            "ticket_number": ticket.ticket_number,
            "subject": ticket.subject,
            "description": ticket.description,
            "category": ticket.category.value,
            "subcategory": ticket.subcategory,
            "priority": ticket.priority.value,
            "status": ticket.status.value,
            "order_id": str(ticket.order_id) if ticket.order_id else None,
            "order_number": getattr(order, "order_number", None),
            "order_verified": order is not None,
            "latest_customer_message": latest_customer_message,
            "message_count": len(messages),
            "last_message_id": str(messages[-1].id) if messages else None,
            "last_message_created_at": messages[-1].created_at.isoformat() if messages else None,
            "conversation_summary": conv_summary.customer_request_summary if conv_summary else None,
            "conversation_summary_version": conv_summary.summary_version if conv_summary else None,
            "queue_name": queue_name,
            "assignment_id": str(assignment.id) if assignment else None,
            "approval_status": approval.status.value if approval else None,
            "agent_run_status": run.status.value if run else None,
            "requires_approval": bool(run.requires_approval) if run else False,
            "resolved_at": ticket.resolved_at.isoformat() if ticket.resolved_at else None,
            "reopened_at": ticket.reopened_at.isoformat() if ticket.reopened_at else None,
            "updated_at": ticket.updated_at.isoformat(),
            "requested_resolution": self._requested_resolution(latest_customer_message),
            "open_question": self._open_question(latest_customer_message, ticket),
            "next_action": self._next_action(ticket, approval, assignment),
        }

    @staticmethod
    def _source_version(context: dict[str, Any]) -> str:
        source = {
            key: context.get(key)
            for key in (
                "order_id",
                "order_verified",
                "message_count",
                "last_message_id",
                "conversation_summary_version",
                "assignment_id",
                "approval_status",
                "status",
                "resolved_at",
                "reopened_at",
            )
        }
        return hashlib.sha256(json.dumps(source, sort_keys=True).encode()).hexdigest()

    @staticmethod
    def _snapshot_context(context: dict[str, Any]) -> dict[str, Any]:
        allowed = {
            "ticket_id",
            "ticket_number",
            "category",
            "priority",
            "status",
            "order_verified",
            "message_count",
            "conversation_summary_version",
            "queue_name",
            "approval_status",
            "requires_approval",
        }
        return {key: context[key] for key in allowed if key in context}

    async def _current_snapshots(self, ticket_id: uuid.UUID) -> list[TicketSummarySnapshot]:
        result = await self.session.execute(
            select(TicketSummarySnapshot).where(
                TicketSummarySnapshot.ticket_id == ticket_id,
                TicketSummarySnapshot.is_current.is_(True),
            )
        )
        return list(result.scalars().all())

    async def _get_ticket(self, ticket_id: uuid.UUID) -> Ticket:
        result = await self.session.execute(
            select(Ticket)
            .where(Ticket.id == ticket_id)
            .execution_options(populate_existing=True)
        )
        ticket = result.scalar_one_or_none()
        if ticket is None:
            raise ResourceNotFoundError("Ticket not found.")
        await self.session.refresh(
            ticket,
            attribute_names=[
                "id",
                "ticket_number",
                "subject",
                "description",
                "category",
                "subcategory",
                "priority",
                "status",
                "order_id",
                "resolved_at",
                "reopened_at",
                "updated_at",
            ],
        )
        return ticket

    async def _latest_conversation(self, ticket_id: uuid.UUID) -> Conversation | None:
        result = await self.session.execute(
            select(Conversation)
            .where(Conversation.ticket_id == ticket_id)
            .order_by(Conversation.created_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def _recent_messages(self, conversation_id: uuid.UUID) -> list[Message]:
        result = await self.session.execute(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.desc())
            .limit(20)
        )
        return list(reversed(result.scalars().all()))

    async def _current_conversation_summary(self, conversation_id: uuid.UUID) -> ConversationSummary | None:
        result = await self.session.execute(
            select(ConversationSummary)
            .where(
                ConversationSummary.conversation_id == conversation_id,
                ConversationSummary.is_current.is_(True),
                ConversationSummary.invalidated_at.is_(None),
            )
            .order_by(ConversationSummary.created_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def _active_assignment(self, ticket_id: uuid.UUID) -> TicketAssignment | None:
        result = await self.session.execute(
            select(TicketAssignment)
            .where(
                TicketAssignment.ticket_id == ticket_id,
                TicketAssignment.status == "active",
            )
            .options(selectinload(TicketAssignment.queue))
        )
        return result.scalar_one_or_none()

    async def _latest_approval(self, ticket_id: uuid.UUID) -> ApprovalRequest | None:
        result = await self.session.execute(
            select(ApprovalRequest)
            .join(AgentRun, ApprovalRequest.agent_run_id == AgentRun.id)
            .where(AgentRun.ticket_id == ticket_id)
            .order_by(ApprovalRequest.created_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def _latest_run(self, ticket_id: uuid.UUID) -> AgentRun | None:
        result = await self.session.execute(
            select(AgentRun)
            .where(AgentRun.ticket_id == ticket_id)
            .order_by(AgentRun.created_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    @staticmethod
    def _requested_resolution(text: str | None) -> str | None:
        if not text:
            return None
        lowered = text.lower()
        if "replacement" in lowered or "replace" in lowered:
            return "Replacement"
        if "refund" in lowered:
            return "Refund"
        if "cancel" in lowered:
            return "Cancellation"
        return None

    @staticmethod
    def _open_question(text: str | None, ticket: Ticket) -> str | None:
        if ticket.status == TicketStatus.WAITING_FOR_CUSTOMER:
            return "Waiting for customer response."
        if text and "?" in text:
            return "Customer asked a question requiring review."
        return None

    @staticmethod
    def _next_action(
        ticket: Ticket,
        approval: ApprovalRequest | None,
        assignment: TicketAssignment | None,
    ) -> str:
        if ticket.status == TicketStatus.RESOLVED:
            return "Confirm resolution details are complete."
        if approval is not None and approval.status.value == "pending":
            return "Review the pending approval request."
        if assignment is None:
            return "Assign or route the ticket to an eligible support agent."
        return "Review the summarized context and respond to the customer."
