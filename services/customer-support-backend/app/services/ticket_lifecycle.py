from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import (
    BusinessRuleError,
    ResourceConflictError,
    ResourceNotFoundError,
)
from app.models.ticket import Ticket, TicketStatus
from app.models.ticket_assignment import TicketAssignment
from app.models.ticket_lifecycle_event import TicketLifecycleEvent
from app.models.user import UserRole
from app.models.message import Message, MessageSenderType, MessageVisibility
from app.services.notification import NotificationService
from app.services.ticket_summary import TicketSummaryService


RESOLUTION_CODES = {
    "answered",
    "refund_recommended",
    "cancellation_recommended",
    "replacement_recommended",
    "payment_guidance_provided",
    "shipping_information_provided",
    "duplicate",
    "spam",
    "invalid_request",
    "customer_withdrew",
    "other",
}
CLOSURE_REASONS = {
    "resolved_confirmed",
    "duplicate",
    "spam",
    "invalid_request",
    "customer_withdrew",
    "stale_after_resolution",
    "administrative",
}
VALID_TRANSITIONS: dict[TicketStatus, set[TicketStatus]] = {
    TicketStatus.OPEN: {TicketStatus.TRIAGED, TicketStatus.CLOSED},
    TicketStatus.TRIAGED: {
        TicketStatus.ASSIGNED,
        TicketStatus.WAITING_FOR_APPROVAL,
        TicketStatus.RESOLVED,
        TicketStatus.CLOSED,
    },
    TicketStatus.ASSIGNED: {
        TicketStatus.IN_PROGRESS,
        TicketStatus.WAITING_FOR_APPROVAL,
        TicketStatus.WAITING_FOR_CUSTOMER,
        TicketStatus.RESOLVED,
        TicketStatus.TRIAGED,
    },
    TicketStatus.IN_PROGRESS: {
        TicketStatus.WAITING_FOR_CUSTOMER,
        TicketStatus.WAITING_FOR_APPROVAL,
        TicketStatus.RESOLVED,
        TicketStatus.ASSIGNED,
        TicketStatus.TRIAGED,
    },
    TicketStatus.WAITING_FOR_CUSTOMER: {
        TicketStatus.IN_PROGRESS,
        TicketStatus.TRIAGED,
        TicketStatus.RESOLVED,
        TicketStatus.CLOSED,
    },
    TicketStatus.WAITING_FOR_APPROVAL: {
        TicketStatus.IN_PROGRESS,
        TicketStatus.RESOLVED,
        TicketStatus.CLOSED,
    },
    TicketStatus.RESOLVED: {
        TicketStatus.CLOSED,
        TicketStatus.IN_PROGRESS,
    },
    TicketStatus.CLOSED: {TicketStatus.OPEN, TicketStatus.IN_PROGRESS},
}
EVENT_TYPE_BY_STATUS = {
    TicketStatus.TRIAGED: "triaged",
    TicketStatus.ASSIGNED: "assigned",
    TicketStatus.IN_PROGRESS: "work_started",
    TicketStatus.WAITING_FOR_CUSTOMER: "waiting_for_customer",
    TicketStatus.WAITING_FOR_APPROVAL: "waiting_for_approval",
    TicketStatus.RESOLVED: "resolved",
    TicketStatus.CLOSED: "closed",
    TicketStatus.OPEN: "reopened",
}
UNSUPPORTED_EXECUTION_PATTERNS = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"\brefund(?:ed)? completed\b",
        r"\bpayment reversed\b",
        r"\border cancelled\b",
        r"\breplacement shipped\b",
        r"\bbank contacted\b",
    )
)


@dataclass(frozen=True)
class TicketTransitionResult:
    ticket: Ticket
    event: TicketLifecycleEvent | None
    changed: bool
    previous_status: TicketStatus
    current_status: TicketStatus
    transition_reason: str | None


class TicketLifecycleService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_current_state(self, ticket_id: uuid.UUID) -> Ticket:
        return await self._get_ticket(ticket_id)

    async def validate_transition(
        self,
        from_status: TicketStatus,
        to_status: TicketStatus,
        *,
        source: str = "manual",
        ticket_id: uuid.UUID | None = None,
    ) -> None:
        if to_status == from_status:
            return
        if to_status == TicketStatus.ASSIGNED:
            if (
                from_status in {TicketStatus.OPEN, TicketStatus.TRIAGED}
                and source != "assignment"
            ):
                raise ResourceConflictError(
                    "Tickets can be marked assigned only by the "
                    "assignment service."
                )
            if ticket_id is not None and not await self._has_active_assignment(
                ticket_id
            ):
                raise ResourceConflictError(
                    "Ticket cannot be marked assigned without an active "
                    "assignment."
                )
            if from_status in {TicketStatus.OPEN, TicketStatus.TRIAGED}:
                return
        if (
            to_status == TicketStatus.WAITING_FOR_APPROVAL
            and source == "approval"
            and from_status
            in {
                TicketStatus.OPEN,
                TicketStatus.TRIAGED,
                TicketStatus.ASSIGNED,
                TicketStatus.IN_PROGRESS,
            }
        ):
            return
        if to_status not in VALID_TRANSITIONS[from_status]:
            raise ResourceConflictError(
                f"Invalid ticket transition: {from_status.value} -> "
                f"{to_status.value}."
            )

    async def transition(
        self,
        *,
        ticket_id: uuid.UUID,
        to_status: TicketStatus,
        actor_user_id: uuid.UUID | None,
        source: str,
        reason: str | None = None,
        resolution_code: str | None = None,
        resolution_summary: str | None = None,
        closure_reason: str | None = None,
        metadata_json: dict[str, Any] | None = None,
        commit: bool = True,
    ) -> TicketTransitionResult:
        ticket = await self._get_ticket_for_update(ticket_id)
        previous_status = ticket.status

        if previous_status == to_status:
            self._validate_same_state_payload(
                ticket=ticket,
                to_status=to_status,
                resolution_code=resolution_code,
                resolution_summary=resolution_summary,
                closure_reason=closure_reason,
            )
            return TicketTransitionResult(
                ticket=ticket,
                event=None,
                changed=False,
                previous_status=previous_status,
                current_status=ticket.status,
                transition_reason=reason,
            )

        await self.validate_transition(
            previous_status,
            to_status,
            source=source,
            ticket_id=ticket_id,
        )
        self._validate_status_payload(
            ticket=ticket,
            from_status=previous_status,
            to_status=to_status,
            resolution_code=resolution_code,
            resolution_summary=resolution_summary,
            closure_reason=closure_reason,
        )

        now = datetime.now(timezone.utc)
        self._apply_ticket_state(
            ticket=ticket,
            to_status=to_status,
            changed_at=now,
            resolution_code=resolution_code,
            resolution_summary=resolution_summary,
            closure_reason=closure_reason,
        )
        event = TicketLifecycleEvent(
            ticket_id=ticket.id,
            from_status=previous_status.value,
            to_status=to_status.value,
            event_type=EVENT_TYPE_BY_STATUS.get(
                to_status,
                "status_changed",
            ),
            actor_user_id=actor_user_id,
            source=source,
            reason=reason,
            resolution_code=resolution_code,
            closure_reason=closure_reason,
            metadata_json=self._safe_metadata(metadata_json or {}),
        )
        self.session.add(event)
        await self.session.flush()
        if to_status in {TicketStatus.RESOLVED, TicketStatus.CLOSED}:
            from app.services.assignment import AssignmentService

            await AssignmentService(
                self.session
            ).cancel_waiting_queue_entries_for_lifecycle(
                ticket.id,
                reason=f"Ticket moved to {to_status.value}; removed from queue.",
                actor_user_id=actor_user_id,
            )
        await self._create_lifecycle_notification(ticket, event)
        await TicketSummaryService(self.session).safe_refresh_after_mutation(
            ticket.id,
            reason=f"lifecycle_{event.event_type}",
        )
        if commit:
            await self.session.commit()
            await self.session.refresh(ticket)
        return TicketTransitionResult(
            ticket=ticket,
            event=event,
            changed=True,
            previous_status=previous_status,
            current_status=ticket.status,
            transition_reason=reason,
        )

    async def triage(
        self,
        *,
        ticket_id: uuid.UUID,
        actor_user_id: uuid.UUID | None,
        source: str = "manual",
        reason: str | None = None,
        commit: bool = True,
    ) -> TicketTransitionResult:
        return await self.transition(
            ticket_id=ticket_id,
            to_status=TicketStatus.TRIAGED,
            actor_user_id=actor_user_id,
            source=source,
            reason=reason,
            commit=commit,
        )

    async def mark_assigned(
        self,
        *,
        ticket_id: uuid.UUID,
        actor_user_id: uuid.UUID | None,
        source: str = "assignment",
        commit: bool = True,
    ) -> TicketTransitionResult:
        ticket = await self._get_ticket(ticket_id)
        if ticket.status in {TicketStatus.OPEN, TicketStatus.TRIAGED}:
            return await self.transition(
                ticket_id=ticket_id,
                to_status=TicketStatus.ASSIGNED,
                actor_user_id=actor_user_id,
                source=source,
                reason="Ticket assigned.",
                commit=commit,
            )
        return TicketTransitionResult(
            ticket=ticket,
            event=None,
            changed=False,
            previous_status=ticket.status,
            current_status=ticket.status,
            transition_reason="Assignment preserves active lifecycle.",
        )

    async def start_work(
        self,
        *,
        ticket_id: uuid.UUID,
        actor_user_id: uuid.UUID | None,
        source: str = "manual",
        commit: bool = True,
    ) -> TicketTransitionResult:
        return await self.transition(
            ticket_id=ticket_id,
            to_status=TicketStatus.IN_PROGRESS,
            actor_user_id=actor_user_id,
            source=source,
            reason="Work started.",
            commit=commit,
        )

    async def wait_for_customer(
        self,
        *,
        ticket_id: uuid.UUID,
        actor_user_id: uuid.UUID | None,
        reason: str | None,
        source: str = "manual",
        commit: bool = True,
    ) -> TicketTransitionResult:
        return await self.transition(
            ticket_id=ticket_id,
            to_status=TicketStatus.WAITING_FOR_CUSTOMER,
            actor_user_id=actor_user_id,
            source=source,
            reason=reason,
            commit=commit,
        )

    async def wait_for_approval(
        self,
        *,
        ticket_id: uuid.UUID,
        actor_user_id: uuid.UUID | None,
        reason: str | None,
        source: str = "manual",
        commit: bool = True,
    ) -> TicketTransitionResult:
        return await self.transition(
            ticket_id=ticket_id,
            to_status=TicketStatus.WAITING_FOR_APPROVAL,
            actor_user_id=actor_user_id,
            source=source,
            reason=reason,
            commit=commit,
        )

    async def resolve(
        self,
        *,
        ticket_id: uuid.UUID,
        actor_user_id: uuid.UUID | None,
        resolution_code: str,
        resolution_summary: str,
        source: str = "manual",
        commit: bool = True,
    ) -> TicketTransitionResult:
        result = await self.transition(
            ticket_id=ticket_id,
            to_status=TicketStatus.RESOLVED,
            actor_user_id=actor_user_id,
            source=source,
            reason=resolution_summary,
            resolution_code=resolution_code,
            resolution_summary=resolution_summary,
            commit=False,
        )
        ticket = result.ticket

        # Ask for deterministic customer confirmation after a proposed resolution.
        if result.changed and result.current_status == TicketStatus.RESOLVED:
            # Fetch the latest conversation
            from app.models.conversation import Conversation
            from sqlalchemy import select

            stmt = (
                select(Conversation)
                .where(Conversation.ticket_id == ticket.id)
                .order_by(Conversation.created_at.desc())
            )
            conversations_res = await self.session.execute(stmt)
            conversations = conversations_res.scalars().all()
            if conversations:
                active_conversation = conversations[0]
                self.session.add(
                    Message(
                        conversation_id=active_conversation.id,
                        sender_id=None,
                        sender_type=MessageSenderType.SYSTEM,
                        visibility=MessageVisibility.CUSTOMER_VISIBLE,
                        content="Did this resolve your issue?",
                        model_generated=False,
                        message_metadata={
                            "operation": "resolution_confirmation_request",
                        },
                    )
                )
                await self.session.flush()

        if commit:
            await self.session.commit()
            await self.session.refresh(ticket)

        return result

    async def confirm_resolution(
        self,
        *,
        ticket_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        resolved: bool,
        commit: bool = True,
    ) -> TicketTransitionResult:
        ticket = await self._get_ticket_for_update(ticket_id)
        if ticket.status != TicketStatus.RESOLVED:
            raise ResourceConflictError(
                "Resolution can be confirmed only for resolved tickets."
            )
        previous_status = ticket.status
        if resolved:
            ticket.feedback_state = "requested"
            event = TicketLifecycleEvent(
                ticket_id=ticket.id,
                from_status=ticket.status.value,
                to_status=ticket.status.value,
                event_type="automatic_transition",
                actor_user_id=actor_user_id,
                source="customer_message",
                reason="Customer confirmed the proposed resolution.",
                metadata_json={
                    "operation": "resolution_confirmation",
                    "customer_confirmed_resolved": True,
                    "feedback_state": ticket.feedback_state,
                },
            )
            self.session.add(event)
            await self.session.flush()
            await TicketSummaryService(self.session).safe_refresh_after_mutation(
                ticket.id,
                reason="customer_confirmed_resolution",
            )
            if commit:
                await self.session.commit()
                await self.session.refresh(ticket)
            return TicketTransitionResult(
                ticket=ticket,
                event=event,
                changed=True,
                previous_status=previous_status,
                current_status=ticket.status,
                transition_reason="Customer confirmed the proposed resolution.",
            )

        return await self.transition(
            ticket_id=ticket.id,
            to_status=TicketStatus.IN_PROGRESS,
            actor_user_id=actor_user_id,
            source="customer_message",
            reason="Customer said the issue is not resolved.",
            metadata_json={
                "operation": "resolution_confirmation",
                "customer_confirmed_resolved": False,
                "previous_resolution_code": ticket.resolution_code,
                "previous_resolution_summary": ticket.resolution_summary,
            },
            commit=commit,
        )

    async def decline_feedback(
        self,
        *,
        ticket_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        commit: bool = True,
    ) -> TicketTransitionResult:
        ticket = await self._get_ticket_for_update(ticket_id)
        if (
            ticket.status != TicketStatus.RESOLVED
            or ticket.feedback_state != "requested"
        ):
            raise ResourceConflictError(
                "Feedback can be declined only after customer-confirmed resolution."
            )
        ticket.feedback_state = "declined"
        event = TicketLifecycleEvent(
            ticket_id=ticket.id,
            from_status=ticket.status.value,
            to_status=ticket.status.value,
            event_type="automatic_transition",
            actor_user_id=actor_user_id,
            source="customer_message",
            reason="Customer declined feedback.",
            metadata_json={
                "operation": "feedback_declined",
                "feedback_state": ticket.feedback_state,
            },
        )
        self.session.add(event)
        await self.session.flush()
        close_result = await self.close(
            ticket_id=ticket.id,
            actor_user_id=actor_user_id,
            closure_reason="resolved_confirmed",
            reason="Feedback declined after customer-confirmed resolution.",
            source="customer_message",
            commit=False,
        )
        if commit:
            await self.session.commit()
            await self.session.refresh(close_result.ticket)
        return close_result

    async def close(
        self,
        *,
        ticket_id: uuid.UUID,
        actor_user_id: uuid.UUID | None,
        closure_reason: str,
        reason: str | None = None,
        source: str = "manual",
        commit: bool = True,
    ) -> TicketTransitionResult:
        return await self.transition(
            ticket_id=ticket_id,
            to_status=TicketStatus.CLOSED,
            actor_user_id=actor_user_id,
            source=source,
            reason=reason,
            closure_reason=closure_reason,
            commit=commit,
        )

    async def reopen(
        self,
        *,
        ticket_id: uuid.UUID,
        actor_user_id: uuid.UUID | None,
        reason: str | None,
        source: str = "manual",
        commit: bool = True,
    ) -> TicketTransitionResult:
        ticket = await self._get_ticket(ticket_id)
        if ticket.status == TicketStatus.RESOLVED:
            target = TicketStatus.IN_PROGRESS
        elif ticket.status == TicketStatus.CLOSED:
            target = (
                TicketStatus.IN_PROGRESS
                if await self._has_active_assignment(ticket_id)
                else TicketStatus.OPEN
            )
        elif ticket.status in {TicketStatus.OPEN, TicketStatus.IN_PROGRESS}:
            return TicketTransitionResult(
                ticket=ticket,
                event=None,
                changed=False,
                previous_status=ticket.status,
                current_status=ticket.status,
                transition_reason=reason,
            )
        else:
            raise ResourceConflictError("Ticket cannot be reopened.")
        return await self.transition(
            ticket_id=ticket_id,
            to_status=target,
            actor_user_id=actor_user_id,
            source=source,
            reason=reason,
            commit=commit,
        )

    async def list_history(
        self,
        ticket_id: uuid.UUID,
        *,
        newest_first: bool = False,
        limit: int = 100,
        offset: int = 0,
    ) -> list[TicketLifecycleEvent]:
        await self._get_ticket(ticket_id)
        statement = select(TicketLifecycleEvent).where(
            TicketLifecycleEvent.ticket_id == ticket_id
        )
        statement = statement.order_by(
            TicketLifecycleEvent.created_at.desc()
            if newest_first
            else TicketLifecycleEvent.created_at.asc()
        )
        result = await self.session.execute(
            statement.limit(limit).offset(offset)
        )
        return list(result.scalars().all())

    async def handle_assignment_created(
        self,
        assignment: TicketAssignment,
        *,
        commit: bool = True,
    ) -> TicketTransitionResult:
        return await self.mark_assigned(
            ticket_id=assignment.ticket_id,
            actor_user_id=assignment.assigned_by_user_id,
            source="assignment",
            commit=commit,
        )

    async def handle_assignment_released(
        self,
        assignment: TicketAssignment,
        *,
        commit: bool = True,
    ) -> TicketTransitionResult:
        if await self._has_active_assignment(assignment.ticket_id):
            ticket = await self._get_ticket(assignment.ticket_id)
            return TicketTransitionResult(
                ticket=ticket,
                event=None,
                changed=False,
                previous_status=ticket.status,
                current_status=ticket.status,
                transition_reason="Ticket still has an active assignment.",
            )
        ticket = await self._get_ticket(assignment.ticket_id)
        if ticket.status in {TicketStatus.ASSIGNED, TicketStatus.IN_PROGRESS}:
            return await self.triage(
                ticket_id=assignment.ticket_id,
                actor_user_id=None,
                source="assignment",
                reason="Ticket unassigned.",
                commit=commit,
            )
        return TicketTransitionResult(
            ticket=ticket,
            event=None,
            changed=False,
            previous_status=ticket.status,
            current_status=ticket.status,
            transition_reason="Unassignment does not change lifecycle.",
        )

    async def handle_approval_created(
        self,
        *,
        ticket_id: uuid.UUID,
        actor_user_id: uuid.UUID | None,
        commit: bool = True,
    ) -> TicketTransitionResult:
        return await self.wait_for_approval(
            ticket_id=ticket_id,
            actor_user_id=actor_user_id,
            source="approval",
            reason="Approval request created.",
            commit=commit,
        )

    async def handle_approval_reviewed(
        self,
        *,
        ticket_id: uuid.UUID,
        actor_user_id: uuid.UUID | None,
        commit: bool = True,
    ) -> TicketTransitionResult:
        return await self.transition(
            ticket_id=ticket_id,
            to_status=TicketStatus.IN_PROGRESS,
            actor_user_id=actor_user_id,
            source="approval",
            reason="Approval reviewed.",
            commit=commit,
        )

    async def handle_customer_message(
        self,
        *,
        ticket_id: uuid.UUID,
        actor_user_id: uuid.UUID | None,
    ) -> TicketTransitionResult:
        ticket = await self._get_ticket(ticket_id)
        if ticket.status != TicketStatus.WAITING_FOR_CUSTOMER:
            return TicketTransitionResult(
                ticket=ticket,
                event=None,
                changed=False,
                previous_status=ticket.status,
                current_status=ticket.status,
                transition_reason="Customer message does not resume ticket.",
            )
        target = (
            TicketStatus.IN_PROGRESS
            if await self._has_active_assignment(ticket_id)
            else TicketStatus.TRIAGED
        )
        return await self.transition(
            ticket_id=ticket_id,
            to_status=target,
            actor_user_id=actor_user_id,
            source="customer_message",
            reason="Customer replied.",
        )

    def _validate_status_payload(
        self,
        *,
        ticket: Ticket,
        from_status: TicketStatus,
        to_status: TicketStatus,
        resolution_code: str | None,
        resolution_summary: str | None,
        closure_reason: str | None,
    ) -> None:
        if to_status == TicketStatus.RESOLVED:
            self._validate_resolution(resolution_code, resolution_summary)
        if to_status == TicketStatus.CLOSED:
            self._validate_closure(
                from_status=from_status,
                closure_reason=closure_reason,
            )

    @staticmethod
    def _validate_resolution(
        resolution_code: str | None,
        resolution_summary: str | None,
    ) -> None:
        if not resolution_code or resolution_code not in RESOLUTION_CODES:
            raise BusinessRuleError("A valid resolution code is required.")
        if not resolution_summary:
            raise BusinessRuleError("Resolution summary is required.")
        for pattern in UNSUPPORTED_EXECUTION_PATTERNS:
            if pattern.search(resolution_summary):
                raise BusinessRuleError(
                    "Resolution summary contains an unsupported execution "
                    "claim."
                )

    @staticmethod
    def _validate_closure(
        *,
        from_status: TicketStatus,
        closure_reason: str | None,
    ) -> None:
        if not closure_reason or closure_reason not in CLOSURE_REASONS:
            raise BusinessRuleError("A valid closure reason is required.")
        if (
            from_status != TicketStatus.RESOLVED
            and closure_reason
            not in {"duplicate", "spam", "invalid_request", "administrative"}
        ):
            raise ResourceConflictError(
                "Unresolved tickets can only be closed with an explicit "
                "administrative closure reason."
            )

    @staticmethod
    def _validate_same_state_payload(
        *,
        ticket: Ticket,
        to_status: TicketStatus,
        resolution_code: str | None,
        resolution_summary: str | None,
        closure_reason: str | None,
    ) -> None:
        if to_status == TicketStatus.RESOLVED and (
            (resolution_code and resolution_code != ticket.resolution_code)
            or (
                resolution_summary
                and resolution_summary != ticket.resolution_summary
            )
        ):
            raise ResourceConflictError(
                "Ticket is already resolved with different metadata."
            )
        if to_status == TicketStatus.CLOSED and (
            closure_reason and closure_reason != ticket.closure_reason
        ):
            raise ResourceConflictError(
                "Ticket is already closed with a different reason."
            )

    @staticmethod
    def _apply_ticket_state(
        *,
        ticket: Ticket,
        to_status: TicketStatus,
        changed_at: datetime,
        resolution_code: str | None,
        resolution_summary: str | None,
        closure_reason: str | None,
    ) -> None:
        ticket.status = to_status
        ticket.last_status_changed_at = changed_at
        if to_status == TicketStatus.RESOLVED:
            ticket.resolved_at = changed_at
            ticket.closed_at = None
            ticket.resolution_code = resolution_code
            ticket.resolution_summary = resolution_summary
            if ticket.feedback_state != "submitted":
                ticket.feedback_state = "eligible"
            return
        if to_status == TicketStatus.CLOSED:
            if ticket.resolved_at is None:
                ticket.resolved_at = changed_at
            ticket.closed_at = changed_at
            ticket.closure_reason = closure_reason
            return
        if to_status in {TicketStatus.OPEN, TicketStatus.IN_PROGRESS}:
            if ticket.closed_at is not None or ticket.status == TicketStatus.OPEN:
                ticket.reopened_at = changed_at
            ticket.resolved_at = None
            ticket.closed_at = None
            ticket.resolution_code = None
            ticket.resolution_summary = None
            ticket.closure_reason = None
            if ticket.feedback_state != "submitted":
                ticket.feedback_state = "not_requested"

    async def _create_lifecycle_notification(
        self,
        ticket: Ticket,
        event: TicketLifecycleEvent,
    ) -> None:
        notification_type_by_event = {
            "waiting_for_customer": "ticket_waiting_for_customer",
            "waiting_for_approval": "ticket_waiting_for_approval",
            "resolved": "ticket_resolved",
            "closed": "ticket_closed",
            "reopened": "ticket_reopened",
        }
        notification_type = notification_type_by_event.get(event.event_type)
        if notification_type is None:
            return
        await NotificationService(self.session).create_notification(
            notification_type=notification_type,
            category="system",
            priority="high"
            if event.event_type
            in {"waiting_for_approval", "reopened"}
            else "normal",
            title=f"Ticket {event.to_status.replace('_', ' ')}",
            message=f"Ticket {ticket.ticket_number} moved to {event.to_status}.",
            ticket_id=ticket.id,
            source_event_type=event.event_type,
            deduplication_key=f"ticket-lifecycle:{ticket.id}:{event.id}",
            metadata_json={
                "from_status": event.from_status,
                "to_status": event.to_status,
                "source": event.source,
            },
        )

    async def _get_ticket(self, ticket_id: uuid.UUID) -> Ticket:
        ticket = await self.session.get(Ticket, ticket_id)
        if ticket is None:
            raise ResourceNotFoundError("Ticket not found.")
        return ticket

    async def _get_ticket_for_update(self, ticket_id: uuid.UUID) -> Ticket:
        result = await self.session.execute(
            select(Ticket).where(Ticket.id == ticket_id).with_for_update()
        )
        ticket = result.scalar_one_or_none()
        if ticket is None:
            raise ResourceNotFoundError("Ticket not found.")
        return ticket

    async def _has_active_assignment(self, ticket_id: uuid.UUID) -> bool:
        result = await self.session.execute(
            select(TicketAssignment)
            .where(
                TicketAssignment.ticket_id == ticket_id,
                TicketAssignment.status == "active",
            )
            .options(selectinload(TicketAssignment.agent_profile))
        )
        return result.scalar_one_or_none() is not None

    @staticmethod
    def _safe_metadata(metadata: dict[str, Any]) -> dict[str, Any]:
        return {
            str(key): value
            for key, value in metadata.items()
            if isinstance(value, (str, int, float, bool, type(None)))
        }


def can_staff_transition_ticket(
    *,
    role: UserRole,
    user_id: uuid.UUID,
    ticket: Ticket,
) -> bool:
    if role in {UserRole.SUPERVISOR, UserRole.ADMINISTRATOR}:
        return True
    return role == UserRole.SUPPORT_AGENT and ticket.assigned_to_id == user_id
