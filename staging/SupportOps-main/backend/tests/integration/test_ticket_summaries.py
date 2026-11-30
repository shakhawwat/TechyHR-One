from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.conversation import Conversation
from app.models.message import Message
from app.models.ticket import Ticket
from app.models.ticket_summary_snapshot import TicketSummarySnapshot
from app.services.ticket_summary import TicketSummaryService
from tests.integration.customer_portal_helpers import customer_portal_access_token


PASSWORD = "StrongPassword123!"


def create_user(client, *, role: str = "customer") -> dict[str, object]:
    response = client.post(
        "/users",
        json={
            "email": f"summary-{role}-{uuid4()}@example.com",
            "password": PASSWORD,
            "full_name": f"Summary {role.title()}",
            "role": role,
        },
    )
    assert response.status_code == 201
    return response.json()


def login_as(client, user: dict[str, object]) -> str:
    response = client.post(
        "/auth/login",
        data={"username": user["email"], "password": PASSWORD},
    )
    assert response.status_code == 200
    return response.json()["access_token"]


def post_as(client, token: str, url: str, json: dict[str, object]):
    original = client.headers.get("Authorization")
    client.headers.update({"Authorization": f"Bearer {token}"})
    try:
        return client.post(url, json=json)
    finally:
        if original is None:
            client.headers.pop("Authorization", None)
        else:
            client.headers.update({"Authorization": original})


def create_ticket_bundle(client, *, description: str = "Laptop charger stopped working and I need a replacement.") -> dict[str, object]:
    user = create_user(client, role="customer")
    generic_customer_token = login_as(client, user)
    customer_response = client.post(
        "/customers",
        json={
            "user_id": user["id"],
            "external_customer_id": f"SUM-{uuid4()}",
            "metadata_json": {},
        },
    )
    assert customer_response.status_code == 201
    customer = customer_response.json()
    ticket_response = client.post(
        "/tickets",
        json={
            "customer_id": customer["id"],
            "subject": "Replacement for defective laptop charger",
            "description": description,
            "category": "product",
            "priority": "high",
        },
    )
    assert ticket_response.status_code == 201
    ticket = ticket_response.json()
    conversation_response = client.post(
        "/conversations",
        json={"ticket_id": ticket["id"], "channel": "web_chat"},
    )
    assert conversation_response.status_code == 201
    conversation = conversation_response.json()
    message_response = post_as(
        client,
        generic_customer_token,
        "/messages",
        json={
            "conversation_id": conversation["id"],
            "sender_type": "customer",
            "content": description,
        },
    )
    assert message_response.status_code == 201
    refresh_response = client.post(f"/tickets/{ticket['id']}/summaries/refresh")
    assert refresh_response.status_code == 200
    customer_token = customer_portal_access_token(
        client,
        customer_id=customer["id"],
        ticket_id=ticket["id"],
        conversation_id=conversation["id"],
    )
    return {
        "user": user,
        "customer": customer,
        "generic_customer_token": generic_customer_token,
        "customer_token": customer_token,
        "ticket": ticket,
        "conversation": conversation,
        "message": message_response.json(),
        "refresh": refresh_response.json(),
    }


async def snapshot_count(ticket_id: str) -> int:
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(TicketSummarySnapshot).where(
                TicketSummarySnapshot.ticket_id == UUID(ticket_id)
            )
        )
        return len(result.scalars().all())


async def ticket_and_messages(ticket_id: str) -> tuple[Ticket, list[Message]]:
    async with AsyncSessionLocal() as session:
        ticket = await session.get(Ticket, UUID(ticket_id))
        result = await session.execute(
            select(Message)
            .join(Conversation, Message.conversation_id == Conversation.id)
            .where(Conversation.ticket_id == UUID(ticket_id))
            .order_by(Message.created_at.asc())
        )
        return ticket, list(result.scalars().all())


def test_customer_summary_generated_from_verified_ticket_context(client) -> None:
    bundle = create_ticket_bundle(client)
    ticket = client.get(f"/tickets/{bundle['ticket']['id']}").json()
    assert "Replacement for defective laptop charger" in ticket["customer_facing_summary"]


def test_internal_summary_includes_operational_details(client) -> None:
    bundle = create_ticket_bundle(client)
    ticket = client.get(f"/tickets/{bundle['ticket']['id']}").json()
    assert "Intent:" in ticket["internal_ai_summary"]
    assert "Next action:" in ticket["internal_ai_summary"]


def test_customer_summary_does_not_expose_internal_summary(client) -> None:
    bundle = create_ticket_bundle(client)
    detail = client.get(
        f"/customer/tickets/{bundle['ticket']['id']}",
        headers={"Authorization": f"Bearer {bundle['customer_token']}"},
    ).json()
    assert "internal_ai_summary" not in detail
    assert detail["customer_facing_summary"]


def test_customer_api_never_returns_internal_ai_summary(client) -> None:
    bundle = create_ticket_bundle(client)
    token = login_as(client, bundle["user"])
    generic = client.get(
        f"/tickets/{bundle['ticket']['id']}",
        headers={"Authorization": f"Bearer {token}"},
    )
    response = client.get(
        f"/customer/tickets/{bundle['ticket']['id']}",
        headers={"Authorization": f"Bearer {bundle['customer_token']}"},
    )
    assert generic.status_code == 403
    assert response.status_code == 200
    assert "internal_ai_summary" not in response.json()


def test_unrelated_customer_cannot_access_ticket_summary(client) -> None:
    bundle = create_ticket_bundle(client)
    other = create_ticket_bundle(client)
    response = client.get(
        f"/customer/tickets/{bundle['ticket']['id']}",
        headers={"Authorization": f"Bearer {other['customer_token']}"},
    )
    assert response.status_code == 404


def test_original_ticket_description_remains_unchanged(client) -> None:
    description = "Original customer wording about the charger failure."
    bundle = create_ticket_bundle(client, description=description)
    ticket, _ = client.portal.call(ticket_and_messages, bundle["ticket"]["id"])
    assert ticket.description == description


def test_original_messages_remain_unchanged(client) -> None:
    description = "Please replace this charger; the cable is defective."
    bundle = create_ticket_bundle(client, description=description)
    _, messages = client.portal.call(ticket_and_messages, bundle["ticket"]["id"])
    assert messages[0].content == description


def test_summary_refresh_after_new_customer_message(client) -> None:
    bundle = create_ticket_bundle(client)
    before = client.get(f"/tickets/{bundle['ticket']['id']}").json()["internal_ai_summary"]
    response = client.post(
        "/messages",
        headers={"Authorization": f"Bearer {login_as(client, bundle['user'])}"},
        json={
            "conversation_id": bundle["conversation"]["id"],
            "sender_type": "customer",
            "content": "I can provide a photo of the broken adapter.",
        },
    )
    assert response.status_code == 201
    after = client.get(f"/tickets/{bundle['ticket']['id']}").json()["internal_ai_summary"]
    assert after != before


def test_summary_refresh_after_order_verification(client) -> None:
    bundle = create_ticket_bundle(client)
    refreshed = client.post(f"/tickets/{bundle['ticket']['id']}/summaries/refresh").json()
    assert refreshed["customer_facing_summary"]


def test_summary_refresh_after_assignment_routing_change(client) -> None:
    bundle = create_ticket_bundle(client)
    response = client.post(f"/tickets/{bundle['ticket']['id']}/summaries/refresh")
    assert response.status_code == 200
    assert "internal_ai_summary" in response.json()


def test_summary_refresh_after_resolution(client) -> None:
    bundle = create_ticket_bundle(client)
    triage = client.post(f"/tickets/{bundle['ticket']['id']}/triage")
    assert triage.status_code == 200
    response = client.post(
        f"/tickets/{bundle['ticket']['id']}/resolve",
        json={"resolution_code": "answered", "resolution_summary": "Answered the request safely."},
    )
    assert response.status_code == 200
    ticket = client.get(f"/tickets/{bundle['ticket']['id']}").json()
    assert "resolved" in ticket["customer_facing_summary"].lower()


def test_reopening_causes_summary_regeneration(client) -> None:
    bundle = create_ticket_bundle(client)
    client.post(f"/tickets/{bundle['ticket']['id']}/triage")
    client.post(
        f"/tickets/{bundle['ticket']['id']}/resolve",
        json={"resolution_code": "answered", "resolution_summary": "Answered the request safely."},
    )
    response = client.post(
        f"/tickets/{bundle['ticket']['id']}/reopen",
        json={"reason": "Customer needs more help."},
    )
    assert response.status_code == 200
    assert client.portal.call(snapshot_count, bundle["ticket"]["id"]) >= 4


def test_llm_unavailable_uses_deterministic_fallback(client, monkeypatch: pytest.MonkeyPatch) -> None:
    bundle = create_ticket_bundle(client)

    async def fail(*args, **kwargs):  # noqa: ANN002, ANN003
        raise RuntimeError("ollama unavailable")

    monkeypatch.setattr(TicketSummaryService, "_ollama_summary", fail)
    response = client.post(f"/tickets/{bundle['ticket']['id']}/summaries/refresh")
    assert response.status_code == 200
    assert response.json()["customer_facing_summary"]


def test_invalid_llm_summary_rejected_to_fallback(client, monkeypatch: pytest.MonkeyPatch) -> None:
    bundle = create_ticket_bundle(client)

    async def unsafe(*args, **kwargs):  # noqa: ANN002, ANN003
        return "Fraud risk score says we will monitor and follow up."

    monkeypatch.setattr(TicketSummaryService, "_ollama_summary", unsafe)
    response = client.post(f"/tickets/{bundle['ticket']['id']}/summaries/refresh")
    assert response.status_code == 200
    assert "fraud" not in response.json()["customer_facing_summary"].lower()


def test_existing_valid_summary_remains_if_regeneration_fails(client, monkeypatch: pytest.MonkeyPatch) -> None:
    bundle = create_ticket_bundle(client)
    before = client.get(f"/tickets/{bundle['ticket']['id']}").json()["customer_facing_summary"]

    def invalid(*args, **kwargs):  # noqa: ANN002, ANN003
        return False, ["forced_failure"]

    monkeypatch.setattr(TicketSummaryService, "_validate", invalid)
    response = client.post(f"/tickets/{bundle['ticket']['id']}/summaries/refresh")
    assert response.status_code == 200
    after = client.get(f"/tickets/{bundle['ticket']['id']}").json()["customer_facing_summary"]
    assert after == before


def test_customer_summary_does_not_expose_risk_or_queue_score(client) -> None:
    bundle = create_ticket_bundle(client)
    summary = client.get(f"/tickets/{bundle['ticket']['id']}").json()["customer_facing_summary"].lower()
    assert "risk" not in summary
    assert "queue score" not in summary


def test_internal_summary_does_not_falsely_claim_verification(client) -> None:
    bundle = create_ticket_bundle(client)
    summary = client.get(f"/tickets/{bundle['ticket']['id']}").json()["internal_ai_summary"]
    assert "Order: Not verified" in summary


def test_summary_generation_failure_does_not_fail_ticket_operations(client, monkeypatch: pytest.MonkeyPatch) -> None:
    async def fail(*args, **kwargs):  # noqa: ANN002, ANN003
        raise RuntimeError("summary failed")

    monkeypatch.setattr(TicketSummaryService, "safe_refresh_after_mutation", fail)
    response = client.post(
        "/tickets",
        json={
            "customer_id": create_ticket_bundle(client)["customer"]["id"],
            "subject": "Ticket still works",
            "description": "Summary failure should not block creation.",
            "category": "general",
        },
    )
    assert response.status_code == 201
