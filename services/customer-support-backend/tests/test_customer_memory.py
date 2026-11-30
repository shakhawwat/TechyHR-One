from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

from app.models.message import Message, MessageSenderType
from app.services.customer_memory import CustomerMemoryService


def make_message(content: str) -> Message:
    return Message(
        id=uuid4(),
        conversation_id=uuid4(),
        sender_id=uuid4(),
        sender_type=MessageSenderType.CUSTOMER,
        content=content,
        redacted_content=None,
        model_generated=False,
        message_metadata={},
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )


def test_explicit_language_preference_stored_candidate() -> None:
    service = CustomerMemoryService(session=SimpleNamespace())

    candidates = service._preference_candidates(
        make_message("Please reply in English.")
    )

    assert candidates[0]["memory"]["memory_type"] == "language_preference"
    assert candidates[0]["memory"]["memory_value_json"] == {
        "language": "English"
    }
    assert candidates[0]["memory"]["is_verified"] is True


def test_inferred_language_preference_detected() -> None:
    messages = [
        make_message("ami order niye help chai"),
        make_message("amar refund niye bangla support chai"),
    ]

    assert CustomerMemoryService._infer_language(messages) == "Bangla"


def test_communication_preference_requires_explicit_source() -> None:
    service = CustomerMemoryService(session=SimpleNamespace())

    assert service._preference_candidates(make_message("hello there")) == []


def test_repeated_extraction_helper_is_idempotent_for_same_value() -> None:
    first = CustomerMemoryService._infer_language(
        [make_message("ami bangla chai"), make_message("amar help chai")]
    )
    second = CustomerMemoryService._infer_language(
        [make_message("ami bangla chai"), make_message("amar help chai")]
    )

    assert first == second
