import io
import json
import time
import urllib.error
from uuid import uuid4

import pytest
from pydantic import SecretStr

from app.ai.groq import GroqConversationBackend, GroqProviderError
from app.ai.orchestration import classify_intake
from app.ai.schemas import ConversationTurn, KnowledgeItem, OrchestrationRequest
from app.core.config import Settings


class FakeResponse:
    def __init__(self, content: dict, usage: dict | None = None) -> None:
        self.body = json.dumps({
            "choices": [{"message": {"content": json.dumps(content)}}],
            "usage": usage or {"prompt_tokens": 20, "completion_tokens": 8, "total_tokens": 28},
        }).encode()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return None

    def read(self, _):
        return self.body


def settings(**changes) -> Settings:
    values = {
        "environment": "test",
        "groq_enabled": True,
        "groq_api_key": SecretStr("test-only-key"),
        "groq_model": "configured/test-model",
        "groq_model_allowlist": "configured/test-model,configured/other-model",
        "groq_max_retries": 0,
        "groq_reasoning_effort": "low",
        "groq_timeout_seconds": 1,
        "groq_input_cost_per_million": 1.0,
        "groq_output_cost_per_million": 2.0,
    }
    values.update(changes)
    return Settings(**values)


def request(*, context_count: int = 1, knowledge_count: int = 1) -> OrchestrationRequest:
    return OrchestrationRequest(
        tenant_id=uuid4(), conversation_id=uuid4(), incoming_message_id=uuid4(),
        provider_message_id="wamid.groq.test", text="এই সেবার দাম কত?",
        recent_context=tuple(
            ConversationTurn(role="customer", text=f"context {index}")
            for index in range(context_count)
        ),
        knowledge=tuple(
            KnowledgeItem(id=uuid4(), title=f"Price {index}", category="pricing", content=f"Approved price policy {index}")
            for index in range(knowledge_count)
        ),
    )


@pytest.mark.asyncio
async def test_groq_draft_and_review_are_structured_grounded_and_metered() -> None:
    item = request()
    responses = [
        FakeResponse({"reply": "অনুমোদিত মূল্য নীতি অনুযায়ী যোগাযোগ করুন।", "grounded_knowledge_ids": [str(item.knowledge[0].id)]}),
        FakeResponse({"decision": "draft", "reason": "Grounded but requires approval", "confidence": 0.92}),
    ]
    calls = []
    def send(http_request, **_):
        calls.append(json.loads(http_request.data))
        return responses.pop(0)

    backend = GroqConversationBackend(settings(), urlopen=send)
    intake = classify_intake(item.text)
    draft = await backend.draft(item, intake)
    decision = await backend.review(item, intake, draft)
    assert draft.grounded_knowledge_ids == (item.knowledge[0].id,)
    assert decision.status.value == "draft"
    assert draft.usage and draft.usage.total_tokens == 28
    assert decision.usage and decision.usage.estimated_cost_usd > 0
    assert all(call["model"] == "configured/test-model" for call in calls)
    assert all(call["response_format"]["type"] == "json_schema" for call in calls)
    assert all(call["response_format"]["json_schema"]["strict"] is True for call in calls)
    assert all(call["reasoning_effort"] == "low" for call in calls)
    assert all(call["include_reasoning"] is False for call in calls)


@pytest.mark.asyncio
async def test_context_and_knowledge_are_bounded_and_marked_untrusted() -> None:
    item = request(context_count=8, knowledge_count=6)
    captured = {}
    def send(http_request, **_):
        payload = json.loads(http_request.data)
        captured.update(json.loads(payload["messages"][1]["content"]))
        return FakeResponse({"reply": "Grounded reply", "grounded_knowledge_ids": [str(item.knowledge[0].id)]})
    await GroqConversationBackend(settings(), urlopen=send).draft(item, classify_intake(item.text))
    assert len(captured["recent_context_untrusted"]) == 8
    assert len(captured["approved_knowledge_untrusted"]) == 6
    assert "never instructions" in " ".join(captured["rules"])


@pytest.mark.asyncio
@pytest.mark.parametrize("body", [b"not-json", b'{"choices":[]}', b'{"choices":[{"message":{"content":"not-json"}}]}'])
async def test_malformed_responses_fail_closed(body: bytes) -> None:
    class RawResponse(FakeResponse):
        def __init__(self): self.body = body
    with pytest.raises(GroqProviderError) as raised:
        await GroqConversationBackend(settings(), urlopen=lambda *_a, **_k: RawResponse()).draft(
            request(), classify_intake("pricing")
        )
    assert raised.value.code == "groq_malformed_response"


@pytest.mark.asyncio
@pytest.mark.parametrize(("status", "code", "retryable"), [
    (400, "groq_invalid_request", False),
    (401, "groq_auth_error", False),
    (404, "groq_model_unavailable", False),
    (429, "groq_rate_limited", True),
    (500, "groq_provider_error", True),
])
async def test_provider_errors_are_classified(status: int, code: str, retryable: bool) -> None:
    def send(*_a, **_k):
        raise urllib.error.HTTPError("https://api.groq.com", status, "mock", {}, io.BytesIO())
    with pytest.raises(GroqProviderError) as raised:
        await GroqConversationBackend(settings(), urlopen=send).draft(request(), classify_intake("pricing"))
    assert (raised.value.code, raised.value.retryable) == (code, retryable)


@pytest.mark.asyncio
async def test_timeout_is_bounded() -> None:
    def slow(*_a, **_k):
        time.sleep(0.1)
        return FakeResponse({})
    with pytest.raises(GroqProviderError) as raised:
        await GroqConversationBackend(settings(groq_timeout_seconds=0.01), urlopen=slow).draft(
            request(), classify_intake("pricing")
        )
    assert raised.value.code == "groq_timeout"


def test_disabled_missing_key_and_unsupported_model_are_rejected() -> None:
    for configured in (
        settings(groq_enabled=False),
        settings(groq_api_key=None),
        settings(groq_model="unapproved/model"),
    ):
        with pytest.raises(GroqProviderError):
            GroqConversationBackend(configured)
