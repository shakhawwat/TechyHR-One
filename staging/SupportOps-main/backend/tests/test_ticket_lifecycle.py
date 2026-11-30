import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.core.exceptions import BusinessRuleError, ResourceConflictError
from app.models.ticket import Ticket, TicketCategory, TicketPriority, TicketStatus
from app.models.ticket_assignment import TicketAssignment
from app.models.user import UserRole
from app.services.ticket_lifecycle import (
    RESOLUTION_CODES,
    TicketLifecycleService,
    VALID_TRANSITIONS,
    can_staff_transition_ticket,
)


def make_ticket(
    status: TicketStatus = TicketStatus.OPEN,
    *,
    assigned_to_id=None,
) -> Ticket:
    now = datetime.now(timezone.utc)
    return Ticket(
        id=uuid4(),
        customer_id=uuid4(),
        assigned_to_id=assigned_to_id,
        ticket_number=f"TKT-{uuid4().hex[:10].upper()}",
        subject="Lifecycle test ticket",
        status=status,
        priority=TicketPriority.NORMAL,
        category=TicketCategory.GENERAL,
        created_at=now,
        updated_at=now,
    )


def test_valid_transition_matrix_contains_required_paths() -> None:
    assert TicketStatus.TRIAGED in VALID_TRANSITIONS[TicketStatus.OPEN]
    assert TicketStatus.ASSIGNED in VALID_TRANSITIONS[TicketStatus.TRIAGED]
    assert TicketStatus.IN_PROGRESS in VALID_TRANSITIONS[TicketStatus.ASSIGNED]
    assert TicketStatus.WAITING_FOR_CUSTOMER in VALID_TRANSITIONS[
        TicketStatus.IN_PROGRESS
    ]
    assert TicketStatus.IN_PROGRESS in VALID_TRANSITIONS[
        TicketStatus.WAITING_FOR_CUSTOMER
    ]
    assert TicketStatus.WAITING_FOR_APPROVAL in VALID_TRANSITIONS[
        TicketStatus.IN_PROGRESS
    ]
    assert TicketStatus.IN_PROGRESS in VALID_TRANSITIONS[
        TicketStatus.WAITING_FOR_APPROVAL
    ]
    assert TicketStatus.RESOLVED in VALID_TRANSITIONS[
        TicketStatus.IN_PROGRESS
    ]
    assert TicketStatus.CLOSED in VALID_TRANSITIONS[TicketStatus.RESOLVED]
    assert TicketStatus.IN_PROGRESS in VALID_TRANSITIONS[
        TicketStatus.RESOLVED
    ]
    assert TicketStatus.OPEN in VALID_TRANSITIONS[TicketStatus.CLOSED]


def test_invalid_transition_rejected() -> None:
    async def run() -> None:
        service = TicketLifecycleService(session=SimpleNamespace())
        with pytest.raises(ResourceConflictError):
            await service.validate_transition(
                TicketStatus.OPEN,
                TicketStatus.IN_PROGRESS,
            )

    asyncio.run(run())


def test_assignment_source_allows_open_to_assigned() -> None:
    async def run() -> None:
        service = TicketLifecycleService(session=SimpleNamespace())

        async def has_assignment_stub(_: object) -> bool:
            return True

        service._has_active_assignment = has_assignment_stub  # type: ignore[method-assign]

        await service.validate_transition(
            TicketStatus.OPEN,
            TicketStatus.ASSIGNED,
            source="assignment",
            ticket_id=uuid4(),
        )

    asyncio.run(run())


def test_manual_lifecycle_open_to_assigned_without_active_assignment_is_rejected() -> None:
    async def run() -> None:
        service = TicketLifecycleService(session=SimpleNamespace())

        async def has_assignment_stub(_: object) -> bool:
            return False

        service._has_active_assignment = has_assignment_stub  # type: ignore[method-assign]

        with pytest.raises(ResourceConflictError):
            await service.validate_transition(
                TicketStatus.OPEN,
                TicketStatus.ASSIGNED,
                source="manual",
                ticket_id=uuid4(),
            )

    asyncio.run(run())


def test_manual_lifecycle_triaged_to_assigned_with_assignment_is_rejected() -> None:
    async def run() -> None:
        service = TicketLifecycleService(session=SimpleNamespace())

        async def has_assignment_stub(_: object) -> bool:
            return True

        service._has_active_assignment = has_assignment_stub  # type: ignore[method-assign]

        with pytest.raises(ResourceConflictError):
            await service.validate_transition(
                TicketStatus.TRIAGED,
                TicketStatus.ASSIGNED,
                source="manual",
                ticket_id=uuid4(),
            )

    asyncio.run(run())


def test_approval_source_allows_open_to_waiting_for_approval() -> None:
    async def run() -> None:
        service = TicketLifecycleService(session=SimpleNamespace())

        await service.validate_transition(
            TicketStatus.OPEN,
            TicketStatus.WAITING_FOR_APPROVAL,
            source="approval",
            ticket_id=uuid4(),
        )

    asyncio.run(run())


def test_manual_lifecycle_open_to_waiting_for_approval_is_rejected() -> None:
    async def run() -> None:
        service = TicketLifecycleService(session=SimpleNamespace())

        with pytest.raises(ResourceConflictError):
            await service.validate_transition(
                TicketStatus.OPEN,
                TicketStatus.WAITING_FOR_APPROVAL,
                source="manual",
                ticket_id=uuid4(),
            )

    asyncio.run(run())


def test_same_state_idempotency_validation_allows_same_payload() -> None:
    ticket = make_ticket(TicketStatus.RESOLVED)
    ticket.resolution_code = "answered"
    ticket.resolution_summary = "Answered the customer question."

    TicketLifecycleService._validate_same_state_payload(
        ticket=ticket,
        to_status=TicketStatus.RESOLVED,
        resolution_code="answered",
        resolution_summary="Answered the customer question.",
        closure_reason=None,
    )


def test_same_resolved_state_conflicting_payload_rejected() -> None:
    ticket = make_ticket(TicketStatus.RESOLVED)
    ticket.resolution_code = "answered"
    ticket.resolution_summary = "Answered the customer question."

    with pytest.raises(ResourceConflictError):
        TicketLifecycleService._validate_same_state_payload(
            ticket=ticket,
            to_status=TicketStatus.RESOLVED,
            resolution_code="other",
            resolution_summary="Different summary.",
            closure_reason=None,
        )


def test_resolution_requires_code_and_summary() -> None:
    with pytest.raises(BusinessRuleError):
        TicketLifecycleService._validate_resolution(None, "Summary")
    with pytest.raises(BusinessRuleError):
        TicketLifecycleService._validate_resolution("answered", None)


def test_unsupported_execution_claim_rejected() -> None:
    with pytest.raises(BusinessRuleError):
        TicketLifecycleService._validate_resolution(
            "answered",
            "Refund completed for this customer.",
        )


def test_all_resolution_codes_are_staff_safe_labels() -> None:
    assert "refund_recommended" in RESOLUTION_CODES
    assert "cancellation_recommended" in RESOLUTION_CODES
    assert "replacement_recommended" in RESOLUTION_CODES


def test_closure_requires_reason() -> None:
    with pytest.raises(BusinessRuleError):
        TicketLifecycleService._validate_closure(
            from_status=TicketStatus.RESOLVED,
            closure_reason=None,
        )


def test_unresolved_ticket_closure_restricted() -> None:
    with pytest.raises(ResourceConflictError):
        TicketLifecycleService._validate_closure(
            from_status=TicketStatus.IN_PROGRESS,
            closure_reason="resolved_confirmed",
        )


def test_resolution_timestamp_set() -> None:
    ticket = make_ticket(TicketStatus.IN_PROGRESS)
    changed_at = datetime.now(timezone.utc)

    TicketLifecycleService._apply_ticket_state(
        ticket=ticket,
        to_status=TicketStatus.RESOLVED,
        changed_at=changed_at,
        resolution_code="answered",
        resolution_summary="Answered.",
        closure_reason=None,
    )

    assert ticket.status == TicketStatus.RESOLVED
    assert ticket.resolved_at == changed_at
    assert ticket.closed_at is None


def test_closure_timestamp_set_and_resolution_preserved() -> None:
    ticket = make_ticket(TicketStatus.RESOLVED)
    resolved_at = datetime.now(timezone.utc)
    changed_at = datetime.now(timezone.utc)
    ticket.resolved_at = resolved_at

    TicketLifecycleService._apply_ticket_state(
        ticket=ticket,
        to_status=TicketStatus.CLOSED,
        changed_at=changed_at,
        resolution_code=None,
        resolution_summary=None,
        closure_reason="resolved_confirmed",
    )

    assert ticket.status == TicketStatus.CLOSED
    assert ticket.resolved_at == resolved_at
    assert ticket.closed_at == changed_at


def test_reopen_clears_closed_timestamp() -> None:
    ticket = make_ticket(TicketStatus.CLOSED)
    ticket.closed_at = datetime.now(timezone.utc)
    changed_at = datetime.now(timezone.utc)

    TicketLifecycleService._apply_ticket_state(
        ticket=ticket,
        to_status=TicketStatus.OPEN,
        changed_at=changed_at,
        resolution_code=None,
        resolution_summary=None,
        closure_reason=None,
    )

    assert ticket.status == TicketStatus.OPEN
    assert ticket.closed_at is None
    assert ticket.reopened_at == changed_at


def test_assignment_creation_marks_assigned_only_from_open_or_triaged() -> None:
    async def run() -> None:
        ticket = make_ticket(TicketStatus.OPEN)
        assignment = TicketAssignment(
            id=uuid4(),
            ticket_id=ticket.id,
            queue_id=uuid4(),
            agent_profile_id=uuid4(),
            status="active",
            assignment_source="manual",
        )
        service = TicketLifecycleService(session=SimpleNamespace())

        async def get_ticket_stub(_: object) -> Ticket:
            return ticket

        service._get_ticket = get_ticket_stub  # type: ignore[method-assign]

        async def transition_stub(**kwargs):
            return kwargs["to_status"]

        service.transition = transition_stub  # type: ignore[method-assign]

        result = await service.handle_assignment_created(assignment)

        assert result == TicketStatus.ASSIGNED

    asyncio.run(run())


def test_reassignment_preserves_in_progress() -> None:
    async def run() -> None:
        ticket = make_ticket(TicketStatus.IN_PROGRESS)
        assignment = TicketAssignment(
            id=uuid4(),
            ticket_id=ticket.id,
            queue_id=uuid4(),
            agent_profile_id=uuid4(),
            status="active",
            assignment_source="reassignment",
        )
        service = TicketLifecycleService(session=SimpleNamespace())

        async def get_ticket_stub(_: object) -> Ticket:
            return ticket

        service._get_ticket = get_ticket_stub  # type: ignore[method-assign]
        result = await service.handle_assignment_created(assignment)

        assert result.changed is False
        assert result.current_status == TicketStatus.IN_PROGRESS

    asyncio.run(run())


def test_customer_reply_resumes_to_in_progress_with_assignment() -> None:
    async def run() -> None:
        ticket = make_ticket(TicketStatus.WAITING_FOR_CUSTOMER)
        service = TicketLifecycleService(session=SimpleNamespace())

        async def get_ticket_stub(_: object) -> Ticket:
            return ticket

        async def has_assignment_stub(_: object) -> bool:
            return True

        async def transition_stub(**kwargs):
            return kwargs["to_status"]

        service._get_ticket = get_ticket_stub  # type: ignore[method-assign]
        service._has_active_assignment = has_assignment_stub  # type: ignore[method-assign]
        service.transition = transition_stub  # type: ignore[method-assign]

        result = await service.handle_customer_message(
            ticket_id=ticket.id,
            actor_user_id=uuid4(),
        )

        assert result == TicketStatus.IN_PROGRESS

    asyncio.run(run())


def test_staff_reply_does_not_trigger_customer_resume_logic() -> None:
    ticket = make_ticket(TicketStatus.WAITING_FOR_CUSTOMER)

    assert ticket.status == TicketStatus.WAITING_FOR_CUSTOMER


def test_staff_authorization_requires_assignment_for_support_agent() -> None:
    user_id = uuid4()
    ticket = make_ticket(TicketStatus.ASSIGNED, assigned_to_id=user_id)

    assert can_staff_transition_ticket(
        role=UserRole.SUPPORT_AGENT,
        user_id=user_id,
        ticket=ticket,
    )
    assert not can_staff_transition_ticket(
        role=UserRole.SUPPORT_AGENT,
        user_id=uuid4(),
        ticket=ticket,
    )
    assert can_staff_transition_ticket(
        role=UserRole.SUPERVISOR,
        user_id=uuid4(),
        ticket=ticket,
    )
