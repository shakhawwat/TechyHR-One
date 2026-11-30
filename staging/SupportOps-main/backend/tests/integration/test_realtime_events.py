from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from datetime import datetime, timezone

import pytest
from httpx import AsyncClient

from app.core.database import AsyncSessionLocal
from app.models.message import Message, MessageSenderType, MessageVisibility
from app.schemas.realtime import AIActivityEvent, MessageCommittedEvent
from app.services.conversation_memory import ConversationMemoryService
from app.services.realtime import RealtimeEventPublisher, RealtimeEventStream
from tests.integration.test_customer_portal import (
    create_support_request,
    login_headers,
)
from tests.integration.test_approvals import create_user as create_user_sync
from tests.integration.test_support_requests import create_user
from tests.integration.test_ticket_response_draft import (
    _create_ticket_conversation,
)


PASSWORD = "StrongPassword123!"


class FakeRedis:
    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail
        self.published: list[tuple[str, str]] = []

    async def publish(self, channel: str, payload: str) -> int:
        if self.fail:
            raise RuntimeError("redis unavailable")
        self.published.append((channel, payload))
        return 1


async def _message_exists(message_id: str) -> bool:
    async with AsyncSessionLocal() as session:
        return await session.get(Message, uuid.UUID(message_id)) is not None


async def _finite_stream(
    self: RealtimeEventStream,
    *,
    request,
    ticket_id: uuid.UUID,
) -> AsyncIterator[str]:
    event = MessageCommittedEvent(
        event_id=uuid.uuid4(),
        event_type="message.committed",
        ticket_id=ticket_id,
        conversation_id=uuid.uuid4(),
        message_id=uuid.uuid4(),
        occurred_at=datetime.now(timezone.utc),
    )
    yield ": connected\n\n"
    yield (
        f"id: {event.event_id}\n"
        "event: message.committed\n"
        f"data: {event.model_dump_json()}\n\n"
    )


@pytest.mark.asyncio
async def test_publisher_emits_minimal_customer_visible_event() -> None:
    redis = FakeRedis()
    ticket_id = uuid.uuid4()
    message = Message(
        id=uuid.uuid4(),
        conversation_id=uuid.uuid4(),
        sender_id=uuid.uuid4(),
        sender_type=MessageSenderType.CUSTOMER,
        visibility=MessageVisibility.CUSTOMER_VISIBLE,
        content="This content must not be published.",
        redacted_content=None,
        model_generated=False,
        message_metadata={"secret": "not allowed"},
    )

    event = await RealtimeEventPublisher(redis).publish_message_committed(
        ticket_id=ticket_id,
        message=message,
    )

    assert event is not None
    assert len(redis.published) == 1
    channel, payload = redis.published[0]
    assert channel == f"supportops:realtime:ticket:{ticket_id}"
    data = MessageCommittedEvent.model_validate_json(payload).model_dump()
    assert set(data) == {
        "event_id",
        "event_type",
        "ticket_id",
        "conversation_id",
        "message_id",
        "occurred_at",
    }
    assert "This content must not be published." not in payload
    assert "secret" not in payload


@pytest.mark.asyncio
async def test_publisher_suppresses_staff_only_messages() -> None:
    redis = FakeRedis()
    message = Message(
        id=uuid.uuid4(),
        conversation_id=uuid.uuid4(),
        sender_id=None,
        sender_type=MessageSenderType.SYSTEM,
        visibility=MessageVisibility.STAFF_ONLY,
        content="Internal note.",
        redacted_content=None,
        model_generated=False,
        message_metadata={"internal": True},
    )

    event = await RealtimeEventPublisher(redis).publish_message_committed(
        ticket_id=uuid.uuid4(),
        message=message,
    )

    assert event is None
    assert redis.published == []


@pytest.mark.asyncio
async def test_redis_publish_failure_is_swallowed() -> None:
    message = Message(
        id=uuid.uuid4(),
        conversation_id=uuid.uuid4(),
        sender_id=uuid.uuid4(),
        sender_type=MessageSenderType.CUSTOMER,
        visibility=MessageVisibility.CUSTOMER_VISIBLE,
        content="Persisted message.",
        redacted_content=None,
        model_generated=False,
        message_metadata={},
    )

    event = await RealtimeEventPublisher(
        FakeRedis(fail=True)
    ).publish_message_committed(
        ticket_id=uuid.uuid4(),
        message=message,
    )

    assert event is None


@pytest.mark.asyncio
async def test_ai_activity_event_payload_is_presentation_safe() -> None:
    redis = FakeRedis()
    ticket_id = uuid.uuid4()
    conversation_id = uuid.uuid4()
    run_id = uuid.uuid4()
    step_id = uuid.uuid4()

    event = await RealtimeEventPublisher(redis).publish_ai_activity(
        ticket_id=ticket_id,
        conversation_id=conversation_id,
        event_type="ai.step_completed",
        label="Checking your order",
        agent_run_id=run_id,
        agent_step_id=step_id,
    )

    assert event is not None
    assert len(redis.published) == 1
    payload = redis.published[0][1]
    data = AIActivityEvent.model_validate_json(payload).model_dump()
    assert data["event_type"] == "ai.step_completed"
    assert data["label"] == "Checking your order"
    assert data["agent_run_id"] == run_id
    assert data["agent_step_id"] == step_id
    assert "prompt" not in payload.lower()
    assert "tool_arguments" not in payload.lower()
    assert "chain_of_thought" not in payload.lower()


@pytest.mark.asyncio
async def test_owner_and_state_events_are_published() -> None:
    redis = FakeRedis()
    ticket_id = uuid.uuid4()
    conversation_id = uuid.uuid4()
    owner_user_id = uuid.uuid4()

    owner = await RealtimeEventPublisher(
        redis,
    ).publish_conversation_owner_changed(
        ticket_id=ticket_id,
        conversation_id=conversation_id,
        owner_type="human",
        owner_user_id=owner_user_id,
    )
    state = await RealtimeEventPublisher(
        redis,
    ).publish_conversation_state_changed(
        ticket_id=ticket_id,
        conversation_id=conversation_id,
        runtime_state="human_working",
    )

    assert owner is not None
    assert state is not None
    assert [item[0] for item in redis.published] == [
        f"supportops:realtime:ticket:{ticket_id}",
        f"supportops:realtime:ticket:{ticket_id}",
    ]
    assert "conversation.owner_changed" in redis.published[0][1]
    assert "conversation.state_changed" in redis.published[1][1]


@pytest.mark.asyncio
async def test_customer_follow_up_publishes_after_commit(
    async_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seeded = await create_support_request(async_client)
    support_request = seeded["support_request"]
    exchange_response = await async_client.post(
        "/customer/portal/claims/exchange",
        json={"token": support_request["portal_claim_token"]},
    )
    customer_headers = {
        "Authorization": f"Bearer {exchange_response.json()['access_token']}",
    }
    published: list[str] = []

    async def record_publish(
        self: RealtimeEventPublisher,
        *,
        ticket_id,
        message,
    ) -> None:
        assert await _message_exists(str(message.id))
        published.append(str(message.id))

    monkeypatch.setattr(
        RealtimeEventPublisher,
        "publish_message_committed",
        record_publish,
    )

    response = await async_client.post(
        f"/customer/tickets/{support_request['ticket_id']}/messages",
        headers=customer_headers,
        json={
            "content": "Please update this ticket in real time.",
            "idempotency_key": f"rt-{uuid.uuid4()}",
        },
    )

    assert response.status_code == 201
    assert published == [response.json()["message"]["message_id"]]


@pytest.mark.asyncio
async def test_customer_follow_up_idempotent_replay_does_not_republish(
    async_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seeded = await create_support_request(async_client)
    support_request = seeded["support_request"]
    exchange_response = await async_client.post(
        "/customer/portal/claims/exchange",
        json={"token": support_request["portal_claim_token"]},
    )
    customer_headers = {
        "Authorization": f"Bearer {exchange_response.json()['access_token']}",
    }
    published: list[str] = []

    async def record_publish(
        self: RealtimeEventPublisher,
        *,
        ticket_id,
        message,
    ) -> None:
        published.append(str(message.id))

    monkeypatch.setattr(
        RealtimeEventPublisher,
        "publish_message_committed",
        record_publish,
    )
    body = {
        "content": "Idempotent realtime follow-up.",
        "idempotency_key": f"rt-idem-{uuid.uuid4()}",
    }

    first = await async_client.post(
        f"/customer/tickets/{support_request['ticket_id']}/messages",
        headers=customer_headers,
        json=body,
    )
    second = await async_client.post(
        f"/customer/tickets/{support_request['ticket_id']}/messages",
        headers=customer_headers,
        json=body,
    )

    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["message"]["message_id"] == second.json()["message"]["message_id"]
    assert published == [first.json()["message"]["message_id"]]


@pytest.mark.asyncio
async def test_customer_own_ticket_sse_and_foreign_ticket_rejected(
    async_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        RealtimeEventStream,
        "stream_ticket_events",
        _finite_stream,
    )
    seeded = await create_support_request(async_client)
    support_request = seeded["support_request"]
    exchange_response = await async_client.post(
        "/customer/portal/claims/exchange",
        json={"token": support_request["portal_claim_token"]},
    )
    customer_headers = {
        "Authorization": f"Bearer {exchange_response.json()['access_token']}",
    }

    own = await async_client.get(
        f"/customer/tickets/{support_request['ticket_id']}/events",
        headers=customer_headers,
    )
    assert own.status_code == 200
    assert own.headers["content-type"].startswith("text/event-stream")
    assert "event: message.committed" in own.text

    intruder = await create_user(
        async_client,
        email=f"rt-intruder-{uuid.uuid4()}@example.com",
        full_name="Realtime Intruder",
    )
    intruder_headers = await login_headers(
        async_client,
        email=intruder["email"],
    )
    foreign = await async_client.get(
        f"/customer/tickets/{support_request['ticket_id']}/events",
        headers=intruder_headers,
    )
    assert foreign.status_code == 404


def test_staff_sse_authorization_and_staff_response_publish(
    client,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        RealtimeEventStream,
        "stream_ticket_events",
        _finite_stream,
    )
    seeded = _create_ticket_conversation(client)
    ticket_id = seeded["ticket"]["id"]
    published: list[str] = []

    async def record_publish(
        self: RealtimeEventPublisher,
        *,
        ticket_id,
        message,
    ) -> None:
        published.append(str(message.id))

    monkeypatch.setattr(
        RealtimeEventPublisher,
        "publish_message_committed",
        record_publish,
    )

    agent = create_user_sync(client, role="support_agent")
    agent_headers = {
        "Authorization": f"Bearer {login_headers_sync(client, agent)}",
    }
    denied = client.get(
        f"/staff/tickets/{ticket_id}/events",
        headers=agent_headers,
    )
    assert denied.status_code == 403

    assign = client.patch(
        f"/tickets/{ticket_id}",
        json={"assigned_to_id": agent["id"]},
    )
    assert assign.status_code == 200
    allowed = client.get(
        f"/staff/tickets/{ticket_id}/events",
        headers=agent_headers,
    )
    assert allowed.status_code == 200
    assert "event: message.committed" in allowed.text

    draft = client.post(
        f"/tickets/{ticket_id}/response-drafts",
        json={
            "current_text": "Thanks for the details. I have added this update to your ticket."
        },
    )
    assert draft.status_code == 201
    sent = client.post(
        f"/tickets/{ticket_id}/response-drafts/{draft.json()['id']}/send",
        json={"expected_version": draft.json()["version"]},
    )
    assert sent.status_code == 200
    assert published == [sent.json()["message_id"]]


def test_failed_draft_transaction_does_not_publish(
    client,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seeded = _create_ticket_conversation(client)
    ticket_id = seeded["ticket"]["id"]
    published: list[str] = []

    async def record_publish(
        self: RealtimeEventPublisher,
        *,
        ticket_id,
        message,
    ) -> None:
        published.append(str(message.id))

    async def fail_mark_summary_stale(self, *, ticket_id, reason):  # type: ignore[no-untyped-def]
        raise RuntimeError("summary invalidation failed")

    monkeypatch.setattr(
        RealtimeEventPublisher,
        "publish_message_committed",
        record_publish,
    )
    monkeypatch.setattr(
        ConversationMemoryService,
        "mark_summary_stale",
        fail_mark_summary_stale,
    )

    draft = client.post(
        f"/tickets/{ticket_id}/response-drafts",
        json={
            "current_text": "Thanks for the details. I have added this update to your ticket."
        },
    )
    assert draft.status_code == 201
    with pytest.raises(RuntimeError, match="summary invalidation failed"):
        client.post(
            f"/tickets/{ticket_id}/response-drafts/{draft.json()['id']}/send",
            json={"expected_version": draft.json()["version"]},
        )

    assert published == []


def login_headers_sync(client, user: dict[str, object]) -> str:
    response = client.post(
        "/auth/login",
        data={
            "username": user["email"],
            "password": PASSWORD,
        },
    )
    assert response.status_code == 200
    return response.json()["access_token"]
