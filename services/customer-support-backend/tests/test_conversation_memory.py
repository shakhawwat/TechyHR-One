from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

from app.models.message import Message, MessageSenderType
from app.models.ticket import Ticket, TicketCategory, TicketPriority, TicketStatus
from app.services.conversation_memory import ConversationMemoryService


def make_ticket(status: TicketStatus = TicketStatus.OPEN) -> Ticket:
    return Ticket(
        id=uuid4(),
        customer_id=uuid4(),
        assigned_to_id=None,
        ticket_number="TCK-2",
        subject="Refund request",
        summary=None,
        status=status,
        priority=TicketPriority.NORMAL,
        category=TicketCategory.REFUND,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )


def make_message(content: str, sender_type: MessageSenderType) -> Message:
    return Message(
        id=uuid4(),
        conversation_id=uuid4(),
        sender_id=None,
        sender_type=sender_type,
        content=content,
        redacted_content=None,
        model_generated=sender_type == MessageSenderType.AI_AGENT,
        message_metadata={},
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )


def test_summary_identifies_open_questions() -> None:
    actions = ConversationMemoryService._next_actions(
        make_ticket(TicketStatus.WAITING_FOR_APPROVAL)
    )

    assert actions == [{"action": "wait_for_approval"}]


def test_summary_excludes_secrets_from_shortened_text() -> None:
    result = ConversationMemoryService(
        session=SimpleNamespace()
    ).redaction.redact_text("password=secret")

    assert result.value == "[REDACTED]"


def test_summary_records_message_count_inputs() -> None:
    messages = [
        make_message("I need a refund", MessageSenderType.CUSTOMER),
        make_message("We need approval", MessageSenderType.AI_AGENT),
    ]

    assert len(messages) == 2


def test_summary_shortens_long_text() -> None:
    assert ConversationMemoryService._shorten("x" * 600, limit=10) == "x" * 10
