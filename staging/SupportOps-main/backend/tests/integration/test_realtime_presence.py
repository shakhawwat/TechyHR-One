from __future__ import annotations

from uuid import uuid4

from app.services.realtime import (
    PRESENCE_TTL_SECONDS,
    TYPING_TTL_SECONDS,
    RealtimeEventPublisher,
)
from tests.integration.test_approvals import auth_headers, create_user
from tests.integration.test_ticket_response_draft import _create_ticket_conversation


def test_staff_presence_requires_ticket_access(client, monkeypatch) -> None:
    seeded = _create_ticket_conversation(client)
    ticket_id = seeded["ticket"]["id"]
    agent = create_user(client, role="support_agent")
    headers = auth_headers(client, agent)
    calls: list[str] = []

    async def record_presence(self, *, ticket_id, actor_role):
        calls.append(f"{actor_role}:{ticket_id}")

    monkeypatch.setattr(
        "app.services.realtime_state.RealtimeStateService.heartbeat_presence",
        record_presence,
    )

    denied = client.post(
        f"/staff/tickets/{ticket_id}/presence",
        headers=headers,
        json={"presence": "online"},
    )
    assert denied.status_code == 403

    assigned = client.patch(
        f"/tickets/{ticket_id}",
        json={"assigned_to_id": agent["id"]},
    )
    assert assigned.status_code == 200
    allowed = client.post(
        f"/staff/tickets/{ticket_id}/presence",
        headers=headers,
        json={"presence": "online"},
    )
    assert allowed.status_code == 200
    assert calls == [f"support:{ticket_id}"]


def test_typing_payload_contains_no_content() -> None:
    published: list[str] = []

    class FakeRedis:
        async def publish(self, channel: str, payload: str) -> int:
            published.append(payload)
            return 1

    event = client_event_loop_run(
        RealtimeEventPublisher(FakeRedis()).publish_typing(
            ticket_id=uuid4(),
            actor_role="customer",
            is_typing=True,
        )
    )

    assert event is not None
    assert event.event_type == "typing.started"
    assert event.is_typing is True
    assert set(event.model_dump()) == {
        "event_id",
        "event_type",
        "ticket_id",
        "actor_role",
        "is_typing",
        "expires_at",
        "occurred_at",
    }
    assert "content" not in published[0]


def test_presence_and_typing_ttls_are_short() -> None:
    assert 30 <= PRESENCE_TTL_SECONDS <= 60
    assert 5 <= TYPING_TTL_SECONDS <= 10


def client_event_loop_run(coro):
    import asyncio

    return asyncio.run(coro)
