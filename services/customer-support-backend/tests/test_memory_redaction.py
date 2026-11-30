import pytest

from app.core.exceptions import BusinessRuleError
from app.services.memory_redaction import MemoryRedactionService


def test_password_redacted() -> None:
    result = MemoryRedactionService().redact_text("password=super-secret")

    assert result.value == "[REDACTED]"
    assert result.redaction_count == 1


def test_bearer_token_redacted() -> None:
    result = MemoryRedactionService().redact_text(
        "Authorization: Bearer abcdefghijklmnopqrstuvwxyz"
    )

    assert "Bearer" not in result.value
    assert result.redaction_count == 1


def test_card_number_redacted() -> None:
    result = MemoryRedactionService().redact_text(
        "My card is 4111111111111111"
    )

    assert "4111111111111111" not in result.value
    assert result.redaction_count == 1


def test_sensitive_trait_memory_rejected() -> None:
    with pytest.raises(BusinessRuleError):
        MemoryRedactionService().validate_memory_value(
            memory_type="religion",
            memory_key="religion",
            memory_value={"religion": "private"},
        )


def test_safe_support_preference_allowed() -> None:
    result = MemoryRedactionService().validate_memory_value(
        memory_type="communication_preference",
        memory_key="preferred_contact_channel",
        memory_value={"channel": "email"},
    )

    assert result.value == {"channel": "email"}
    assert result.redaction_count == 0
