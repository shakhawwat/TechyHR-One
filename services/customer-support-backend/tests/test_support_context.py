from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

from app.models.ticket import Ticket, TicketCategory, TicketPriority, TicketStatus
from app.services.support_context import SupportContextService


def make_ticket(status: TicketStatus = TicketStatus.OPEN) -> Ticket:
    return Ticket(
        id=uuid4(),
        customer_id=uuid4(),
        assigned_to_id=None,
        ticket_number="TCK-1",
        subject="Payment pending",
        summary=None,
        status=status,
        priority=TicketPriority.NORMAL,
        category=TicketCategory.PAYMENT,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )


def test_context_builder_ticket_dict_includes_lifecycle_status() -> None:
    ticket = make_ticket(TicketStatus.WAITING_FOR_APPROVAL)

    data = SupportContextService._ticket_dict(ticket)

    assert data["status"] == "waiting_for_approval"
    assert data["category"] == "payment"


def test_context_builder_does_not_mutate_ticket() -> None:
    ticket = make_ticket(TicketStatus.OPEN)
    before = ticket.status

    SupportContextService._ticket_dict(ticket)

    assert ticket.status == before


def test_context_warning_reports_expired_memory_count() -> None:
    warnings = SupportContextService._warnings(None, 2)

    assert "No current conversation summary is available." in warnings
    assert "Some customer memories are expired and excluded." in warnings


def test_context_service_can_be_constructed_without_side_effects() -> None:
    service = SupportContextService(session=SimpleNamespace())

    assert service.session is not None
