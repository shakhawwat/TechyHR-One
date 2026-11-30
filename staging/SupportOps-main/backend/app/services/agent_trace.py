import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.exceptions import ResourceNotFoundError
from app.models.agent_run import AgentRun
from app.models.agent_step import AgentStep
from app.models.approval_request import ApprovalRequest
from app.models.conversation import Conversation
from app.models.memory_generation_event import MemoryGenerationEvent
from app.models.message import Message
from app.models.notification import Notification
from app.models.ticket import Ticket
from app.models.ticket_assignment_event import TicketAssignmentEvent
from app.models.ticket_internal_note import TicketInternalNote
from app.models.ticket_lifecycle_event import TicketLifecycleEvent
from app.services.memory_redaction import MemoryRedactionService


class AgentTraceService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.redaction = MemoryRedactionService()

    async def get_agent_run_trace(self, agent_run_id: uuid.UUID) -> dict[str, Any]:
        run = await self._get_run(agent_run_id)
        steps = await self._steps(agent_run_id)
        approval = await self._latest_approval(agent_run_id)
        assignment = await self._latest_assignment_event(run.ticket_id)
        lifecycle = await self._latest_lifecycle(run.ticket_id)
        notifications = await self._notifications(run.ticket_id)
        memory_events = await self._memory_events(run.ticket_id)
        events = [self._step_event(step) for step in steps]
        if approval is not None:
            events.append(self._approval_event(approval))
        if assignment is not None:
            events.append(self._assignment_event(assignment))
        if lifecycle is not None:
            events.append(self._lifecycle_event(lifecycle))
        events.extend(self._notification_event(item) for item in notifications)
        events.extend(self._memory_event(item) for item in memory_events)
        ordered = self._order_events(events)
        return {
            "agent_run_id": run.id,
            "ticket_id": run.ticket_id,
            "status": run.status.value,
            "intent": run.intent,
            "risk_level": run.risk_level.value if run.risk_level else None,
            "requires_approval": run.requires_approval,
            "started_at": run.started_at,
            "completed_at": run.completed_at,
            "total_duration_ms": self._duration_ms(run.started_at, run.completed_at),
            "steps": ordered,
            "decisions": self.get_related_decisions(run),
            "approval": self._approval_summary(approval),
            "assignment": self._assignment_summary(assignment),
            "lifecycle": self._lifecycle_summary(lifecycle),
            "notifications": [self._notification_summary(item) for item in notifications],
            "memory_context": self._safe_mapping(
                dict(run.state_json or {}).get("support_context") or {}
            ),
            "warnings": self._warnings(run, steps, approval),
        }

    async def get_ticket_timeline(
        self,
        ticket_id: uuid.UUID,
        *,
        limit: int | None = None,
        offset: int = 0,
    ) -> dict[str, Any]:
        ticket = await self.session.get(Ticket, ticket_id)
        if ticket is None:
            raise ResourceNotFoundError("Ticket not found.")
        safe_limit = min(limit or settings.trace_max_events, settings.trace_max_events)
        events: list[dict[str, Any]] = [
            {
                "event_id": str(ticket.id),
                "event_type": "ticket_created",
                "source_type": "ticket",
                "source_id": str(ticket.id),
                "timestamp": ticket.created_at,
                "status": ticket.status.value,
                "title": "Ticket created",
                "summary": ticket.subject,
                "metadata_json": {"category": ticket.category.value},
            }
        ]
        events.extend(self._message_event(item) for item in await self._messages(ticket_id))
        events.extend(self._run_event(item) for item in await self._runs(ticket_id))
        events.extend(self._approval_event(item) for item in await self._approvals(ticket_id=ticket_id))
        events.extend(self._assignment_event(item) for item in await self._assignment_events(ticket_id))
        events.extend(self._lifecycle_event(item) for item in await self._lifecycle_events(ticket_id))
        events.extend(self._notification_event(item) for item in await self._notifications(ticket_id))
        events.extend(self._memory_event(item) for item in await self._memory_events(ticket_id))
        events.extend(self._note_event(item) for item in await self._notes(ticket_id))
        ordered = self._order_events(events)
        total = len(ordered)
        return {
            "ticket_id": ticket.id,
            "events": ordered[offset : offset + safe_limit],
            "limit": safe_limit,
            "offset": offset,
            "total": total,
        }

    async def get_trace_summary(self, agent_run_id: uuid.UUID) -> dict[str, Any]:
        trace = await self.get_agent_run_trace(agent_run_id)
        return {
            "agent_run_id": trace["agent_run_id"],
            "status": trace["status"],
            "event_count": len(trace["steps"]),
            "warnings": trace["warnings"],
        }

    async def get_step_detail(
        self,
        *,
        agent_run_id: uuid.UUID,
        step_id: uuid.UUID,
    ) -> dict[str, Any]:
        step = await self.session.get(AgentStep, step_id)
        if step is None or step.agent_run_id != agent_run_id:
            raise ResourceNotFoundError("Agent step not found.")
        event = self._step_event(step)
        event["sequence"] = step.sequence_number
        return {
            "step": event,
            "input_json": self._safe_mapping(step.input_json),
            "output_json": self._safe_mapping(step.output_json),
        }

    def get_related_decisions(self, run: AgentRun) -> dict[str, Any]:
        state = dict(run.state_json or {})
        return self._safe_mapping(
            {
                "queue": state.get("escalation_queue"),
                "handoff_type": state.get("escalation_handoff_type"),
                "sla_minutes": state.get("sla_minutes"),
                "reason_codes": state.get("escalation_reason_codes") or [],
            }
        )

    def _step_event(self, step: AgentStep) -> dict[str, Any]:
        return {
            "event_id": step.id,
            "event_type": self._event_type_for_step(step.step_name),
            "source_type": "agent_step",
            "source_id": step.id,
            "timestamp": step.started_at or step.created_at,
            "sequence": step.sequence_number,
            "status": step.status.value,
            "title": step.step_name,
            "summary": f"Agent step {step.step_name} {step.status.value}.",
            "duration_ms": step.latency_ms,
            "reason_codes": self._reason_codes(step.output_json),
            "confidence": self._confidence(step.output_json),
            "input_references": [],
            "output_json": self._safe_mapping(step.output_json),
            "error_code": "step_failed" if step.error_message else None,
            "error_message": self._safe_error(step.error_message),
            "metadata_json": {},
        }

    def _approval_event(self, approval: ApprovalRequest) -> dict[str, Any]:
        return {
            "event_id": approval.id,
            "event_type": f"approval_{approval.status.value}",
            "source_type": "approval_request",
            "source_id": approval.id,
            "timestamp": approval.reviewed_at or approval.created_at,
            "status": approval.status.value,
            "title": "Approval request",
            "summary": "Approval request status changed.",
            "duration_ms": self._duration_ms(approval.created_at, approval.reviewed_at),
            "reason_codes": [],
            "confidence": None,
            "input_references": [{"agent_run_id": str(approval.agent_run_id)}],
            "output_json": self._safe_mapping(approval.approval_metadata),
            "error_code": None,
            "error_message": None,
            "metadata_json": {"reviewed_by_id": str(approval.reviewed_by_id) if approval.reviewed_by_id else None},
        }

    def _assignment_event(self, event: TicketAssignmentEvent) -> dict[str, Any]:
        return {
            "event_id": event.id,
            "event_type": f"assignment_{event.event_type}",
            "source_type": "ticket_assignment_event",
            "source_id": event.id,
            "timestamp": event.created_at,
            "status": event.event_type,
            "title": "Assignment event",
            "summary": event.reason or event.event_type,
            "duration_ms": None,
            "reason_codes": [],
            "confidence": None,
            "input_references": [],
            "output_json": self._safe_mapping(event.metadata_json),
            "error_code": None,
            "error_message": None,
            "metadata_json": {},
        }

    def _lifecycle_event(self, event: TicketLifecycleEvent) -> dict[str, Any]:
        return {
            "event_id": event.id,
            "event_type": "lifecycle_changed",
            "source_type": "ticket_lifecycle_event",
            "source_id": event.id,
            "timestamp": event.created_at,
            "status": event.to_status,
            "title": "Lifecycle changed",
            "summary": f"{event.from_status} -> {event.to_status}",
            "duration_ms": None,
            "reason_codes": [],
            "confidence": None,
            "input_references": [],
            "output_json": self._safe_mapping(event.metadata_json),
            "error_code": None,
            "error_message": None,
            "metadata_json": {"source": event.source},
        }

    def _notification_event(self, notification: Notification) -> dict[str, Any]:
        return {
            "event_id": notification.id,
            "event_type": "notification_created",
            "source_type": "notification",
            "source_id": notification.id,
            "timestamp": notification.created_at,
            "status": notification.category,
            "title": notification.title,
            "summary": notification.message,
            "duration_ms": None,
            "reason_codes": [],
            "confidence": None,
            "input_references": [],
            "output_json": {},
            "error_code": None,
            "error_message": None,
            "metadata_json": self._safe_mapping(notification.metadata_json),
        }

    def _memory_event(self, event: MemoryGenerationEvent) -> dict[str, Any]:
        return {
            "event_id": event.id,
            "event_type": event.event_type,
            "source_type": "memory_generation_event",
            "source_id": event.id,
            "timestamp": event.created_at,
            "status": None,
            "title": "Memory event",
            "summary": event.event_type,
            "duration_ms": None,
            "reason_codes": [],
            "confidence": None,
            "input_references": [],
            "output_json": {},
            "error_code": None,
            "error_message": None,
            "metadata_json": self._safe_mapping(event.metadata_json),
        }

    def _message_event(self, message: Message) -> dict[str, Any]:
        redacted = self.redaction.redact_text(message.redacted_content or message.content)
        return {
            "event_id": message.id,
            "event_type": "message_received",
            "source_type": "message",
            "source_id": message.id,
            "timestamp": message.created_at,
            "status": message.sender_type.value,
            "title": "Message",
            "summary": str(redacted.value)[:200],
            "duration_ms": None,
            "reason_codes": [],
            "confidence": None,
            "input_references": [],
            "output_json": {},
            "error_code": None,
            "error_message": None,
            "metadata_json": {"sender_type": message.sender_type.value},
        }

    def _run_event(self, run: AgentRun) -> dict[str, Any]:
        return {
            "event_id": run.id,
            "event_type": "agent_run_completed" if run.completed_at else "agent_run_started",
            "source_type": "agent_run",
            "source_id": run.id,
            "timestamp": run.started_at or run.created_at,
            "status": run.status.value,
            "title": "Agent run",
            "summary": f"Agent run {run.status.value}.",
            "duration_ms": self._duration_ms(run.started_at, run.completed_at),
            "reason_codes": [],
            "confidence": float(run.confidence) if run.confidence is not None else None,
            "input_references": [],
            "output_json": {},
            "error_code": "agent_run_failed" if run.error_message else None,
            "error_message": self._safe_error(run.error_message),
            "metadata_json": {"intent": run.intent},
        }

    async def _get_run(self, agent_run_id: uuid.UUID) -> AgentRun:
        statement = (
            select(AgentRun)
            .options(selectinload(AgentRun.steps), selectinload(AgentRun.approval_requests))
            .where(AgentRun.id == agent_run_id)
        )
        result = await self.session.execute(statement)
        run = result.scalar_one_or_none()
        if run is None:
            raise ResourceNotFoundError("Agent run not found.")
        return run

    async def _steps(self, agent_run_id: uuid.UUID) -> list[AgentStep]:
        result = await self.session.execute(
            select(AgentStep)
            .where(AgentStep.agent_run_id == agent_run_id)
            .order_by(AgentStep.sequence_number)
        )
        return list(result.scalars().all())

    async def _approvals(self, *, ticket_id: uuid.UUID) -> list[ApprovalRequest]:
        result = await self.session.execute(
            select(ApprovalRequest)
            .join(AgentRun, ApprovalRequest.agent_run_id == AgentRun.id)
            .where(AgentRun.ticket_id == ticket_id)
            .order_by(ApprovalRequest.created_at)
        )
        return list(result.scalars().all())

    async def _latest_approval(self, agent_run_id: uuid.UUID) -> ApprovalRequest | None:
        result = await self.session.execute(
            select(ApprovalRequest)
            .where(ApprovalRequest.agent_run_id == agent_run_id)
            .order_by(ApprovalRequest.created_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def _assignment_events(self, ticket_id: uuid.UUID) -> list[TicketAssignmentEvent]:
        result = await self.session.execute(
            select(TicketAssignmentEvent)
            .where(TicketAssignmentEvent.ticket_id == ticket_id)
            .order_by(TicketAssignmentEvent.created_at)
        )
        return list(result.scalars().all())

    async def _latest_assignment_event(
        self,
        ticket_id: uuid.UUID,
    ) -> TicketAssignmentEvent | None:
        result = await self.session.execute(
            select(TicketAssignmentEvent)
            .where(TicketAssignmentEvent.ticket_id == ticket_id)
            .order_by(TicketAssignmentEvent.created_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def _lifecycle_events(self, ticket_id: uuid.UUID) -> list[TicketLifecycleEvent]:
        result = await self.session.execute(
            select(TicketLifecycleEvent)
            .where(TicketLifecycleEvent.ticket_id == ticket_id)
            .order_by(TicketLifecycleEvent.created_at)
        )
        return list(result.scalars().all())

    async def _latest_lifecycle(self, ticket_id: uuid.UUID) -> TicketLifecycleEvent | None:
        result = await self.session.execute(
            select(TicketLifecycleEvent)
            .where(TicketLifecycleEvent.ticket_id == ticket_id)
            .order_by(TicketLifecycleEvent.created_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def _notifications(self, ticket_id: uuid.UUID) -> list[Notification]:
        result = await self.session.execute(
            select(Notification)
            .where(Notification.ticket_id == ticket_id)
            .order_by(Notification.created_at)
            .limit(settings.trace_max_events)
        )
        return list(result.scalars().all())

    async def _memory_events(self, ticket_id: uuid.UUID) -> list[MemoryGenerationEvent]:
        result = await self.session.execute(
            select(MemoryGenerationEvent)
            .where(MemoryGenerationEvent.ticket_id == ticket_id)
            .order_by(MemoryGenerationEvent.created_at)
        )
        return list(result.scalars().all())

    async def _messages(self, ticket_id: uuid.UUID) -> list[Message]:
        result = await self.session.execute(
            select(Message)
            .join(Conversation, Message.conversation_id == Conversation.id)
            .where(Conversation.ticket_id == ticket_id)
            .order_by(Message.created_at)
            .limit(settings.trace_max_events)
        )
        return list(result.scalars().all())

    async def _runs(self, ticket_id: uuid.UUID) -> list[AgentRun]:
        result = await self.session.execute(
            select(AgentRun)
            .where(AgentRun.ticket_id == ticket_id)
            .order_by(AgentRun.created_at)
        )
        return list(result.scalars().all())

    async def _notes(self, ticket_id: uuid.UUID) -> list[TicketInternalNote]:
        result = await self.session.execute(
            select(TicketInternalNote)
            .where(TicketInternalNote.ticket_id == ticket_id)
            .order_by(TicketInternalNote.created_at)
        )
        return list(result.scalars().all())

    def _note_event(self, note: TicketInternalNote) -> dict[str, Any]:
        event_type = (
            "internal_note_updated" if note.is_edited else "internal_note_created"
        )
        return {
            "event_id": note.id,
            "event_type": event_type,
            "source_type": "ticket_internal_note",
            "source_id": note.id,
            "timestamp": note.created_at,
            "status": "edited" if note.is_edited else "created",
            "title": "Internal note",
            # Safe summary — never includes note body for audit trail
            "summary": "Internal note added by staff.",
            "duration_ms": None,
            "reason_codes": [],
            "confidence": None,
            "input_references": [],
            "output_json": {},
            "error_code": None,
            "error_message": None,
            "metadata_json": {"note_id": str(note.id)},
        }

    def _order_events(self, events: list[dict[str, Any]]) -> list[dict[str, Any]]:
        fallback = datetime.min.replace(tzinfo=timezone.utc)
        ordered = sorted(events, key=lambda item: item["timestamp"] or fallback)
        for index, event in enumerate(ordered, start=1):
            event["sequence"] = event.get("sequence") or index
        return ordered[: settings.trace_max_events]

    @staticmethod
    def _duration_ms(started_at: datetime | None, completed_at: datetime | None) -> int | None:
        if started_at is None or completed_at is None:
            return None
        return int((completed_at - started_at).total_seconds() * 1000)

    @staticmethod
    def _reason_codes(payload: dict[str, Any]) -> list[str]:
        codes = []
        for key, value in payload.items():
            if key.endswith("reason_codes") and isinstance(value, list):
                codes.extend(str(item) for item in value)
        return codes

    @staticmethod
    def _confidence(payload: dict[str, Any]) -> float | None:
        value = payload.get("confidence")
        return float(value) if isinstance(value, (int, float)) else None

    @staticmethod
    def _event_type_for_step(step_name: str) -> str:
        mapping = {
            "classify_intent": "intent_classified",
            "assess_risk": "risk_classified",
            "lookup_order": "order_lookup_completed",
            "retrieve_knowledge": "knowledge_retrieved",
            "draft_response": "draft_generated",
            "validate_draft": "draft_validated",
        }
        return mapping.get(step_name, "agent_step")

    def _safe_mapping(self, value: Any) -> dict[str, Any]:
        if not isinstance(value, dict):
            return {}
        return self.redaction.sanitize_metadata(value).value

    def _safe_error(self, value: str | None) -> str | None:
        if not value:
            return None
        return str(self.redaction.redact_text(value).value)[:500]

    @staticmethod
    def _approval_summary(approval: ApprovalRequest | None) -> dict[str, Any] | None:
        if approval is None:
            return None
        return {"approval_request_id": str(approval.id), "status": approval.status.value}

    @staticmethod
    def _assignment_summary(event: TicketAssignmentEvent | None) -> dict[str, Any] | None:
        if event is None:
            return None
        return {"event_id": str(event.id), "event_type": event.event_type}

    @staticmethod
    def _lifecycle_summary(event: TicketLifecycleEvent | None) -> dict[str, Any] | None:
        if event is None:
            return None
        return {"from_status": event.from_status, "to_status": event.to_status}

    @staticmethod
    def _notification_summary(notification: Notification) -> dict[str, Any]:
        return {"notification_id": str(notification.id), "type": notification.notification_type}

    @staticmethod
    def _warnings(
        run: AgentRun,
        steps: list[AgentStep],
        approval: ApprovalRequest | None,
    ) -> list[str]:
        warnings = []
        if run.started_at is None or run.completed_at is None:
            warnings.append("missing timing data")
        if run.requires_approval and approval is None:
            warnings.append("missing approval record")
        if any(step.output_json == {} for step in steps):
            warnings.append("incomplete agent-step output")
        return warnings
