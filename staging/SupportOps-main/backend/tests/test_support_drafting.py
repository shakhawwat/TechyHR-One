from unittest.mock import AsyncMock, patch

import pytest

from app.services.llm import (
    DraftRequest,
    DraftResult,
)
from app.services.draft_validation import (
    DraftValidator,
    RedundantQuestionContext,
)
from app.services.support_drafting import (
    SupportDraftingService,
)
from app.agents.nodes import DeterministicSupportNodes


def build_request() -> DraftRequest:
    return DraftRequest(
        ticket_number="TKT-TEST-001",
        ticket_subject="Package delayed",
        ticket_category="shipping",
        ticket_priority="high",
        customer_message="My package is delayed.",
        intent="shipping_issue",
        risk_level="medium",
        requires_approval=False,
        customer_context={},
        order_context=[],
        knowledge_context=[],
    )


def build_known_context_request() -> DraftRequest:
    return DraftRequest(
        ticket_number="TKT-TEST-002",
        ticket_subject="Order status question",
        ticket_category="shipping",
        ticket_priority="normal",
        customer_message=(
            "My order ORD-1006 has not arrived. "
            "The email is customer-6@example.com."
        ),
        intent="shipping_issue",
        risk_level="low",
        requires_approval=False,
        customer_context={
            "email": "customer-6@example.com",
            "full_name": "Customer 6",
        },
        order_context=[
            {
                "order_number": "ORD-1006",
                "tracking_number": "TRK123456",
                "payment_status": "paid",
                "fulfillment_status": "shipped",
            }
        ],
        knowledge_context=[],
        has_verified_order=True,
        has_tracking_number=True,
    )


@pytest.mark.asyncio
async def test_successful_llm_draft_records_telemetry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "app.services.support_drafting.settings."
        "llm_draft_enabled",
        True,
    )

    provider = AsyncMock()
    provider.draft_support_response.return_value = (
        DraftResult(
            content="Please provide your tracking number.",
            model_name="llama3.2",
            provider="ollama",
            prompt_version="support-draft-v1",
        )
    )

    with patch(
        "app.services.support_drafting."
        "get_llm_provider",
        return_value=provider,
    ):
        result = await SupportDraftingService().generate(
            request=build_request(),
            fallback_factory=lambda: "fallback",
        )

    assert result.provider == "ollama"
    assert result.model_name == "llama3.2"
    assert result.used_fallback is False
    assert result.fallback_reason is None
    assert result.latency_ms >= 0


@pytest.mark.asyncio
async def test_provider_failure_uses_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "app.services.support_drafting.settings."
        "llm_draft_enabled",
        True,
    )

    provider = AsyncMock()
    provider.draft_support_response.side_effect = (
        ConnectionError("Ollama unavailable")
    )

    with patch(
        "app.services.support_drafting."
        "get_llm_provider",
        return_value=provider,
    ):
        result = await SupportDraftingService().generate(
            request=build_request(),
            fallback_factory=lambda: (
                "Deterministic fallback response."
            ),
        )

    assert result.provider == "deterministic"
    assert result.model_name == "deterministic-rules"
    assert result.used_fallback is True
    assert result.fallback_reason == "ConnectionError"
    assert result.latency_ms >= 0


@pytest.mark.asyncio
async def test_disabled_llm_uses_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "app.services.support_drafting.settings."
        "llm_draft_enabled",
        False,
    )

    result = await SupportDraftingService().generate(
        request=build_request(),
        fallback_factory=lambda: (
            "Deterministic fallback response."
        ),
    )

    assert result.provider == "deterministic"
    assert result.used_fallback is True
    assert result.fallback_reason == "llm_disabled"


@pytest.mark.asyncio
async def test_cleaned_draft_records_was_cleaned(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "app.services.support_drafting.settings."
        "llm_draft_enabled",
        True,
    )

    provider = AsyncMock()
    provider.draft_support_response.return_value = (
        DraftResult(
            content=(
                "Please provide your tracking number.\n\n"
                "Best regards,\n"
                "[Your Support Team]"
            ),
            model_name="llama3.2",
            provider="ollama",
            prompt_version="support-draft-v1",
        )
    )

    with patch(
        "app.services.support_drafting."
        "get_llm_provider",
        return_value=provider,
    ):
        result = await SupportDraftingService().generate(
            request=build_request(),
            fallback_factory=lambda: "fallback",
        )

    assert result.provider == "ollama"
    assert result.was_cleaned is True
    assert "[Your Support Team]" not in result.content
    assert "Best regards" not in result.content


@pytest.mark.asyncio
async def test_rejected_llm_draft_preserves_violations(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "app.services.support_drafting.settings."
        "llm_draft_enabled",
        True,
    )

    provider = AsyncMock()
    provider.draft_support_response.return_value = (
        DraftResult(
            content=(
                "The latest carrier scan shows "
                "that your package is delayed."
            ),
            model_name="llama3.2",
            provider="ollama",
            prompt_version="support-draft-v1",
        )
    )

    with patch(
        "app.services.support_drafting."
        "get_llm_provider",
        return_value=provider,
    ):
        result = await SupportDraftingService().generate(
            request=DraftRequest(
                ticket_number="TKT-TEST-001",
                ticket_subject="Package delayed",
                ticket_category="shipping",
                ticket_priority="high",
                customer_message=(
                    "Please check my package."
                ),
                intent="shipping_issue",
                risk_level="medium",
                requires_approval=False,
                customer_context={},
                order_context=[],
                knowledge_context=[],
                has_verified_order=False,
                has_tracking_number=True,
                has_carrier_scan=False,
            ),
            fallback_factory=lambda: (
                "We do not have a verified carrier "
                "scan available."
            ),
        )

    assert result.used_fallback is True
    assert result.fallback_reason == "ValueError"
    assert (
        "unsupported_carrier_scan_claim"
        in result.validation_violations
    )


@pytest.mark.asyncio
async def test_rejected_llm_draft_contradicts_known_tracking_number(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "app.services.support_drafting.settings."
        "llm_draft_enabled",
        True,
    )

    provider = AsyncMock()
    provider.draft_support_response.return_value = (
        DraftResult(
            content=(
                "We do not have any verified tracking information "
                "for your order. I will keep you informed."
            ),
            model_name="qwen2.5:7b",
            provider="ollama",
            prompt_version="support-draft-v1",
        )
    )

    with patch(
        "app.services.support_drafting."
        "get_llm_provider",
        return_value=provider,
    ):
        result = await SupportDraftingService().generate(
            request=build_known_context_request(),
            fallback_factory=lambda: (
                "The tracking number on file is TRK123456. "
                "A support agent can review the shipment record next."
            ),
        )

    assert result.used_fallback is True
    assert "contradicts_available_tracking_number" in (
        result.validation_violations
    )
    assert any(
        violation.startswith("unsupported_action:")
        for violation in result.validation_violations
    )


def test_generic_customer_support_signature_is_removed() -> None:
    result = DraftValidator().validate(
        "I found order ORD-1006 in our records.\n\n"
        "Best regards,\n"
        "Customer Support"
    )

    assert result.content == "I found order ORD-1006 in our records."


@pytest.mark.asyncio
async def test_known_order_number_question_uses_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "app.services.support_drafting.settings."
        "llm_draft_enabled",
        True,
    )

    provider = AsyncMock()
    provider.draft_support_response.return_value = (
        DraftResult(
            content="Could you provide your order number?",
            model_name="qwen2.5:7b",
            provider="ollama",
            prompt_version="support-draft-v1",
        )
    )

    with patch(
        "app.services.support_drafting."
        "get_llm_provider",
        return_value=provider,
    ):
        result = await SupportDraftingService().generate(
            request=build_known_context_request(),
            fallback_factory=lambda: (
                "I found order ORD-1006 in our records. "
                "A support agent can review the shipment details next."
            ),
        )

    assert result.used_fallback is True
    assert "redundant_question:order_number" in (
        result.validation_violations
    )
    assert "provide your order number" not in result.content.lower()


@pytest.mark.asyncio
async def test_known_email_question_uses_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "app.services.support_drafting.settings."
        "llm_draft_enabled",
        True,
    )

    provider = AsyncMock()
    provider.draft_support_response.return_value = (
        DraftResult(
            content="Please confirm the email on the order.",
            model_name="qwen2.5:7b",
            provider="ollama",
            prompt_version="support-draft-v1",
        )
    )

    with patch(
        "app.services.support_drafting."
        "get_llm_provider",
        return_value=provider,
    ):
        result = await SupportDraftingService().generate(
            request=build_known_context_request(),
            fallback_factory=lambda: (
                "I found the order under "
                "customer-6@example.com and can continue review."
            ),
        )

    assert result.used_fallback is True
    assert "redundant_question:customer_email" in (
        result.validation_violations
    )


@pytest.mark.asyncio
async def test_known_tracking_number_question_uses_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "app.services.support_drafting.settings."
        "llm_draft_enabled",
        True,
    )

    provider = AsyncMock()
    provider.draft_support_response.return_value = (
        DraftResult(
            content="Can you share the tracking number?",
            model_name="qwen2.5:7b",
            provider="ollama",
            prompt_version="support-draft-v1",
        )
    )

    with patch(
        "app.services.support_drafting."
        "get_llm_provider",
        return_value=provider,
    ):
        result = await SupportDraftingService().generate(
            request=build_known_context_request(),
            fallback_factory=lambda: (
                "The tracking number on file is TRK123456."
            ),
        )

    assert result.used_fallback is True
    assert "redundant_question:tracking_number" in (
        result.validation_violations
    )


def test_missing_order_number_question_is_allowed() -> None:
    result = DraftValidator().validate(
        "Could you provide your order number?",
        question_context=RedundantQuestionContext(),
    )

    assert result.is_valid is True
    assert result.violations == []


def test_customer_message_answer_prevents_repeated_order_question() -> None:
    result = DraftValidator().validate(
        "What is your order number?",
        question_context=RedundantQuestionContext(
            recent_customer_messages=(
                "My order number is ORD-1006.",
            ),
        ),
    )

    assert result.is_valid is False
    assert "redundant_question:order_number" in result.violations


@pytest.mark.asyncio
async def test_deterministic_fallback_does_not_expose_internal_language() -> None:
    nodes = DeterministicSupportNodes(None)  # type: ignore[arg-type]

    draft = await nodes._build_deterministic_draft(
        {
            "ticket_number": "TKT-SHOULD-NOT-LEAK",
            "intent": "shipping_issue",
            "order_context": [{"order_number": "ORD-1006"}],
            "knowledge_context": [
                {
                    "document_title": "Shipping Delay Guidance",
                    "document_version": "version 99",
                    "content": "If latest_shipment_event is present, use it.",
                }
            ],
        }
    )

    lowered = draft.lower()
    assert "tkt-should-not-leak" not in lowered
    assert "policy reference" not in lowered
    assert "shipping delay guidance" not in lowered
    assert "version 99" not in lowered
    assert "latest_shipment_event" not in lowered
    assert "regarding ticket" not in lowered


@pytest.mark.asyncio
async def test_deterministic_fallback_acknowledges_attachment_safely() -> None:
    nodes = DeterministicSupportNodes(None)  # type: ignore[arg-type]

    draft = await nodes._build_deterministic_draft(
        {
            "intent": "order_issue",
            "attachment_count": 1,
            "order_context": [{"order_number": "ORD-1006"}],
        }
    )

    lowered = draft.lower()
    assert "attachment" in lowered
    assert "support agent can review the file" in lowered
    assert "image shows" not in lowered
    assert "i can see the damage" not in lowered
    assert "appears broken" not in lowered
