from __future__ import annotations

from typing import Any

import httpx
import pytest

from app.core.config import settings
from app.services.llm import (
    DraftRequest,
    DraftResult,
    GroqLLMProvider,
    LLMProviderConfigurationError,
    LLMProviderResponseError,
    OllamaLLMProvider,
    get_llm_provider,
)
from app.services.support_drafting import SupportDraftingService


def build_request() -> DraftRequest:
    return DraftRequest(
        ticket_number="TKT-GROQ-001",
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


class FakeGroqResponse:
    def __init__(
        self,
        *,
        status_code: int = 200,
        body: Any | None = None,
        json_error: Exception | None = None,
    ) -> None:
        self.status_code = status_code
        self._body = body
        self._json_error = json_error
        self.request = httpx.Request(
            "POST",
            "https://api.groq.test/chat/completions",
        )

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise httpx.HTTPStatusError(
                "provider error",
                request=self.request,
                response=httpx.Response(
                    self.status_code,
                    request=self.request,
                ),
            )

    def json(self) -> Any:
        if self._json_error is not None:
            raise self._json_error
        return self._body


class FakeGroqAsyncClient:
    calls: list[dict[str, Any]] = []
    response: FakeGroqResponse | None = None
    side_effect: Exception | None = None
    timeout: float | None = None

    def __init__(self, *, timeout: float) -> None:
        self.__class__.timeout = timeout

    async def __aenter__(self) -> FakeGroqAsyncClient:
        return self

    async def __aexit__(self, *args: object) -> None:
        return None

    async def post(
        self,
        url: str,
        *,
        headers: dict[str, str],
        json: dict[str, Any],
    ) -> FakeGroqResponse:
        self.__class__.calls.append(
            {
                "url": url,
                "headers": headers,
                "json": json,
            }
        )
        if self.__class__.side_effect is not None:
            raise self.__class__.side_effect
        if self.__class__.response is None:
            raise AssertionError("Fake response was not configured.")
        return self.__class__.response


@pytest.fixture(autouse=True)
def reset_fake_client() -> None:
    FakeGroqAsyncClient.calls = []
    FakeGroqAsyncClient.response = None
    FakeGroqAsyncClient.side_effect = None
    FakeGroqAsyncClient.timeout = None


def configure_groq(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "llm_provider", "groq")
    monkeypatch.setattr(settings, "groq_api_key", "test-groq-key")
    monkeypatch.setattr(settings, "groq_base_url", "https://api.groq.test/v1")
    monkeypatch.setattr(settings, "groq_chat_model", "groq-test-model")
    monkeypatch.setattr(settings, "groq_timeout_seconds", 12.5)


def test_default_llm_provider_is_groq() -> None:
    assert type(settings).model_fields["llm_provider"].default == "groq"


def test_llm_provider_groq_selects_groq_provider(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    configure_groq(monkeypatch)

    provider = get_llm_provider()

    assert isinstance(provider, GroqLLMProvider)
    assert provider.provider_name == "groq"


def test_llm_provider_ollama_still_selects_ollama_provider(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "llm_provider", "ollama")

    provider = get_llm_provider()

    assert isinstance(provider, OllamaLLMProvider)
    assert provider.provider_name == "ollama"


@pytest.mark.asyncio
async def test_groq_request_uses_configured_base_url_model_and_auth_header(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    configure_groq(monkeypatch)
    monkeypatch.setattr(
        "app.services.llm.httpx.AsyncClient",
        FakeGroqAsyncClient,
    )
    FakeGroqAsyncClient.response = FakeGroqResponse(
        body={
            "choices": [
                {
                    "message": {
                        "content": "Thanks for contacting support.",
                    }
                }
            ]
        }
    )

    result = await GroqLLMProvider().draft_support_response(
        build_request()
    )

    assert result == DraftResult(
        content="Thanks for contacting support.",
        model_name="groq-test-model",
        provider="groq",
        prompt_version="support-draft-v1",
    )
    assert FakeGroqAsyncClient.timeout == 12.5
    assert FakeGroqAsyncClient.calls[0]["url"] == (
        "https://api.groq.test/v1/chat/completions"
    )
    assert FakeGroqAsyncClient.calls[0]["headers"][
        "Authorization"
    ] == "Bearer test-groq-key"
    assert FakeGroqAsyncClient.calls[0]["json"]["model"] == (
        "groq-test-model"
    )
    assert FakeGroqAsyncClient.calls[0]["json"]["temperature"] == (
        settings.llm_temperature
    )


@pytest.mark.asyncio
async def test_groq_provider_does_not_log_secret(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    configure_groq(monkeypatch)
    monkeypatch.setattr(
        "app.services.llm.httpx.AsyncClient",
        FakeGroqAsyncClient,
    )
    FakeGroqAsyncClient.response = FakeGroqResponse(
        body={
            "choices": [
                {
                    "message": {
                        "content": "Safe draft.",
                    }
                }
            ]
        }
    )

    await GroqLLMProvider().draft_support_response(build_request())

    assert "test-groq-key" not in caplog.text
    assert "Authorization" not in caplog.text


def test_groq_missing_api_key_fails_safely(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    configure_groq(monkeypatch)
    monkeypatch.setattr(settings, "groq_api_key", "")

    with pytest.raises(LLMProviderConfigurationError) as exc:
        GroqLLMProvider()

    assert "GROQ_API_KEY" in str(exc.value)
    assert "test-groq-key" not in str(exc.value)


def test_groq_missing_model_fails_safely(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    configure_groq(monkeypatch)
    monkeypatch.setattr(settings, "groq_chat_model", "")

    with pytest.raises(LLMProviderConfigurationError) as exc:
        GroqLLMProvider()

    assert "GROQ_CHAT_MODEL" in str(exc.value)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "status_code",
    [401, 403, 429, 500, 503],
)
async def test_groq_http_errors_fail_safely(
    monkeypatch: pytest.MonkeyPatch,
    status_code: int,
) -> None:
    configure_groq(monkeypatch)
    monkeypatch.setattr(
        "app.services.llm.httpx.AsyncClient",
        FakeGroqAsyncClient,
    )
    FakeGroqAsyncClient.response = FakeGroqResponse(
        status_code=status_code,
        body={},
    )

    with pytest.raises(LLMProviderResponseError) as exc:
        await GroqLLMProvider().draft_support_response(
            build_request()
        )

    assert f"HTTP {status_code}" in str(exc.value)
    assert "test-groq-key" not in str(exc.value)


@pytest.mark.asyncio
async def test_groq_timeout_fails_safely(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    configure_groq(monkeypatch)
    monkeypatch.setattr(
        "app.services.llm.httpx.AsyncClient",
        FakeGroqAsyncClient,
    )
    FakeGroqAsyncClient.side_effect = httpx.TimeoutException(
        "timeout"
    )

    with pytest.raises(LLMProviderResponseError) as exc:
        await GroqLLMProvider().draft_support_response(
            build_request()
        )

    assert "timed out" in str(exc.value)
    assert "test-groq-key" not in str(exc.value)


@pytest.mark.asyncio
async def test_groq_connection_failure_fails_safely(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    configure_groq(monkeypatch)
    monkeypatch.setattr(
        "app.services.llm.httpx.AsyncClient",
        FakeGroqAsyncClient,
    )
    FakeGroqAsyncClient.side_effect = httpx.ConnectError(
        "connection failed"
    )

    with pytest.raises(LLMProviderResponseError) as exc:
        await GroqLLMProvider().draft_support_response(
            build_request()
        )

    assert "failed before a response" in str(exc.value)
    assert "test-groq-key" not in str(exc.value)


@pytest.mark.asyncio
async def test_groq_malformed_response_fails_safely(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    configure_groq(monkeypatch)
    monkeypatch.setattr(
        "app.services.llm.httpx.AsyncClient",
        FakeGroqAsyncClient,
    )
    FakeGroqAsyncClient.response = FakeGroqResponse(
        json_error=ValueError("not json"),
    )

    with pytest.raises(LLMProviderResponseError) as exc:
        await GroqLLMProvider().draft_support_response(
            build_request()
        )

    assert "malformed JSON" in str(exc.value)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "body",
    [
        {},
        {"choices": []},
        {"choices": [{}]},
        {"choices": [{"message": {}}]},
        {"choices": [{"message": {"content": ""}}]},
    ],
)
async def test_groq_empty_or_missing_content_fails_safely(
    monkeypatch: pytest.MonkeyPatch,
    body: dict[str, Any],
) -> None:
    configure_groq(monkeypatch)
    monkeypatch.setattr(
        "app.services.llm.httpx.AsyncClient",
        FakeGroqAsyncClient,
    )
    FakeGroqAsyncClient.response = FakeGroqResponse(body=body)

    with pytest.raises(LLMProviderResponseError):
        await GroqLLMProvider().draft_support_response(
            build_request()
        )


@pytest.mark.asyncio
async def test_groq_failure_triggers_existing_deterministic_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    configure_groq(monkeypatch)
    monkeypatch.setattr(settings, "llm_draft_enabled", True)
    monkeypatch.setattr(
        "app.services.llm.httpx.AsyncClient",
        FakeGroqAsyncClient,
    )
    FakeGroqAsyncClient.response = FakeGroqResponse(
        status_code=500,
        body={},
    )
    monkeypatch.setattr(
        "app.services.llm.OllamaLLMProvider",
        lambda: pytest.fail("Ollama must not be invoked for Groq failure."),
    )

    result = await SupportDraftingService().generate(
        request=build_request(),
        fallback_factory=lambda: "Deterministic fallback response.",
    )

    assert result.provider == "deterministic"
    assert result.used_fallback is True
    assert result.fallback_reason == "LLMProviderResponseError"
    assert FakeGroqAsyncClient.calls


@pytest.mark.asyncio
async def test_llm_provider_groq_never_contacts_ollama(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    configure_groq(monkeypatch)
    monkeypatch.setattr(
        "app.services.llm.httpx.AsyncClient",
        FakeGroqAsyncClient,
    )
    FakeGroqAsyncClient.response = FakeGroqResponse(
        body={
            "choices": [
                {
                    "message": {
                        "content": "Groq draft.",
                    }
                }
            ]
        }
    )
    monkeypatch.setattr(
        "app.services.llm.OllamaLLMProvider",
        lambda: pytest.fail("Ollama must not be selected."),
    )

    provider = get_llm_provider()
    result = await provider.draft_support_response(build_request())

    assert result.provider == "groq"
    assert result.content == "Groq draft."
