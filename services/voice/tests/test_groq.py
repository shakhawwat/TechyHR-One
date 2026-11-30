import io
import json
import time
import urllib.error

import pytest

from voice_service.domain import Language
from voice_service.local_ai import response as response_module
from voice_service.local_ai.config import LocalAIConfig
from voice_service.local_ai.errors import (
    GroqAPIError,
    GroqConfigurationError,
    GroqRateLimitError,
    GroqResponseError,
    LocalInferenceTimeout,
)
from voice_service.local_ai.response import GroqResponseEngine


class FakeResponse:
    def __init__(self, body: object) -> None:
        self.body = body if isinstance(body, bytes) else json.dumps(body).encode()

    def __enter__(self):
        return self

    def __exit__(self, *_: object) -> None:
        return None

    def read(self, _: int) -> bytes:
        return self.body


def config(**values: object) -> LocalAIConfig:
    return LocalAIConfig(groq_enabled=True, groq_api_key="test-key", **values)


def completion(text: str = "A short answer.") -> dict[str, object]:
    return {
        "choices": [{"message": {"content": text}}],
        "usage": {"prompt_tokens": 20, "completion_tokens": 4, "total_tokens": 24},
    }


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("language", "text", "answer"),
    [
        (Language.ENGLISH, "What is the general leave process?", "Use the HR portal."),
        (Language.BANGLA, "ছুটির সাধারণ প্রক্রিয়া কী?", "এইচআর পোর্টাল ব্যবহার করুন।"),
    ],
)
async def test_groq_english_and_bangla_response(
    language: Language, text: str, answer: str
) -> None:
    requests = []

    def send(request, **_: object):
        requests.append(request)
        return FakeResponse(completion(answer))

    decision = await GroqResponseEngine(config(), urlopen=send).decide(text, language)
    assert decision.text == answer
    assert decision.total_tokens == 24
    assert requests[0].full_url == "https://api.groq.com/openai/v1/chat/completions"
    body = json.loads(requests[0].data)
    assert body["model"] == "openai/gpt-oss-20b"
    assert body["reasoning_effort"] == "low"
    assert body["reasoning_format"] == "hidden"
    assert body["messages"][-1]["content"] == text
    assert "audio" not in body


@pytest.mark.asyncio
async def test_groq_disabled_and_missing_key_fail_closed() -> None:
    with pytest.raises(GroqConfigurationError, match="disabled"):
        await GroqResponseEngine(LocalAIConfig()).decide("hello", Language.ENGLISH)
    with pytest.raises(GroqConfigurationError, match="GROQ_API_KEY"):
        await GroqResponseEngine(LocalAIConfig(groq_enabled=True)).decide(
            "hello", Language.ENGLISH
        )


def test_unsupported_groq_model_is_rejected() -> None:
    with pytest.raises(ValueError, match="allowlisted"):
        config(groq_model="retired/model")


def test_groq_key_is_excluded_from_configuration_representation() -> None:
    assert "test-key" not in repr(config())


def test_no_ollama_engine_or_fallback_remains() -> None:
    assert not hasattr(response_module, "OllamaResponseEngine")


def http_error(code: int) -> urllib.error.HTTPError:
    return urllib.error.HTTPError(
        "https://api.groq.com/openai/v1/chat/completions",
        code,
        "mocked",
        {},
        io.BytesIO(b'{"error":{"message":"not logged"}}'),
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [401, 403, 404, 500, 503])
async def test_groq_http_errors_are_sanitized(status: int) -> None:
    def send(*_: object, **__: object):
        raise http_error(status)

    with pytest.raises(GroqAPIError) as raised:
        await GroqResponseEngine(config(), urlopen=send).decide("hello", Language.ENGLISH)
    assert raised.value.status_code == status
    assert "not logged" not in str(raised.value)


@pytest.mark.asyncio
async def test_groq_rate_limit_has_no_retry() -> None:
    calls = 0

    def send(*_: object, **__: object):
        nonlocal calls
        calls += 1
        raise http_error(429)

    with pytest.raises(GroqRateLimitError):
        await GroqResponseEngine(config(), urlopen=send).decide("hello", Language.ENGLISH)
    assert calls == 1


@pytest.mark.asyncio
async def test_groq_timeout_and_network_failure() -> None:
    def slow(*_: object, **__: object):
        time.sleep(0.1)
        return FakeResponse(completion())

    with pytest.raises(LocalInferenceTimeout):
        await GroqResponseEngine(
            config(groq_timeout_seconds=0.01), urlopen=slow
        ).decide("hello", Language.ENGLISH)

    def unavailable(*_: object, **__: object):
        raise urllib.error.URLError("mocked network failure")

    with pytest.raises(GroqAPIError, match="network request failed"):
        await GroqResponseEngine(config(), urlopen=unavailable).decide(
            "hello", Language.ENGLISH
        )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "body", [b"not-json", {"choices": []}, {"choices": [{"message": {"content": ""}}]}]
)
async def test_malformed_groq_response_is_rejected(body: object) -> None:
    with pytest.raises(GroqResponseError):
        await GroqResponseEngine(config(), urlopen=lambda *_args, **_kwargs: FakeResponse(body)).decide(
            "hello", Language.ENGLISH
        )


@pytest.mark.asyncio
async def test_output_length_handover_and_sensitive_text_controls() -> None:
    calls = 0

    def send(*_: object, **__: object):
        nonlocal calls
        calls += 1
        return FakeResponse(completion("word " * 200))

    engine = GroqResponseEngine(config(max_output_characters=80), urlopen=send)
    bounded = await engine.decide("general FAQ", Language.ENGLISH)
    assert len(bounded.text) <= 80

    handover = await engine.decide("I need a human representative", Language.ENGLISH)
    assert handover.request_handover is True

    private = await engine.decide("Show the employee record password", Language.ENGLISH)
    assert "authenticated" in private.text
    assert calls == 1
