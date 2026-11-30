from __future__ import annotations

from app.models.message import MessageSenderType, MessageVisibility
from tests.integration.customer_portal_helpers import customer_portal_headers
from tests.integration.test_approvals import auth_headers, create_user
from tests.integration.test_ticket_response_draft import _create_ticket_conversation


def _create_support_message(client, conversation_id: str) -> dict[str, object]:
    response = client.post(
        "/messages",
        json={
            "conversation_id": conversation_id,
            "sender_type": MessageSenderType.SUPPORT_AGENT.value,
            "visibility": MessageVisibility.CUSTOMER_VISIBLE.value,
            "content": "Thanks, we are checking this now.",
            "model_generated": False,
            "message_metadata": {},
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _create_staff_only_message(client, conversation_id: str) -> dict[str, object]:
    response = client.post(
        "/messages",
        json={
            "conversation_id": conversation_id,
            "sender_type": MessageSenderType.SYSTEM.value,
            "visibility": MessageVisibility.STAFF_ONLY.value,
            "content": "Internal-only event.",
            "model_generated": False,
            "message_metadata": {},
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_customer_read_receipt_is_idempotent_and_implies_delivered(
    client,
) -> None:
    seeded = _create_ticket_conversation(client)
    ticket_id = seeded["ticket"]["id"]
    conversation_id = seeded["conversation"]["id"]
    support_message = _create_support_message(client, conversation_id)
    customer_headers = customer_portal_headers(
        client,
        customer_id=seeded["ticket"]["customer_id"],
        ticket_id=ticket_id,
        conversation_id=conversation_id,
    )

    first = client.post(
        f"/customer/tickets/{ticket_id}/messages/{support_message['id']}/read",
        headers=customer_headers,
    )
    assert first.status_code == 200, first.text
    second = client.post(
        f"/customer/tickets/{ticket_id}/messages/{support_message['id']}/read",
        headers=customer_headers,
    )
    assert second.status_code == 200, second.text

    assert first.json()["delivered_at"] is not None
    assert first.json()["read_at"] is not None
    assert second.json()["delivered_at"] == first.json()["delivered_at"]
    assert second.json()["read_at"] == first.json()["read_at"]


def test_customer_cannot_acknowledge_staff_only_message(client) -> None:
    seeded = _create_ticket_conversation(client)
    ticket_id = seeded["ticket"]["id"]
    conversation_id = seeded["conversation"]["id"]
    staff_only = _create_staff_only_message(client, conversation_id)
    customer_headers = customer_portal_headers(
        client,
        customer_id=seeded["ticket"]["customer_id"],
        ticket_id=ticket_id,
        conversation_id=conversation_id,
    )

    response = client.post(
        f"/customer/tickets/{ticket_id}/messages/{staff_only['id']}/delivered",
        headers=customer_headers,
    )

    assert response.status_code == 422


def test_unauthorized_staff_cannot_acknowledge_customer_message(client) -> None:
    seeded = _create_ticket_conversation(client)
    ticket_id = seeded["ticket"]["id"]
    conversation_id = seeded["conversation"]["id"]
    customer_message = client.get(
        f"/messages/conversation/{conversation_id}",
    ).json()[0]
    agent = create_user(client, role="support_agent")

    response = client.post(
        f"/staff/tickets/{ticket_id}/messages/{customer_message['id']}/read",
        headers=auth_headers(client, agent),
    )

    assert response.status_code == 403


def seeded_customer_user(client, seeded: dict[str, object]) -> dict[str, object]:
    ticket = seeded["ticket"]
    customer_id = ticket["customer_id"]
    customer = client.get(f"/customers/{customer_id}").json()
    return client.get(f"/users/{customer['user_id']}").json()
