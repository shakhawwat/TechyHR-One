from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.core.database import AsyncSessionLocal
from app.models.conversation import Conversation
from app.models.message import Message
from app.models.ticket_lifecycle_event import TicketLifecycleEvent


def create_user(
    client: TestClient,
    *,
    role: str = "customer",
) -> dict[str, object]:
    response = client.post(
        "/users",
        json={
            "email": f"lifecycle-user-{uuid4()}@example.com",
            "password": "StrongPassword123!",
            "full_name": "Lifecycle Test User",
            "role": role,
        },
    )
    assert response.status_code == 201
    return response.json()


def login_as(client: TestClient, user: dict[str, object]) -> str:
    response = client.post(
        "/auth/login",
        data={
            "username": user["email"],
            "password": "StrongPassword123!",
        },
    )
    assert response.status_code == 200
    return response.json()["access_token"]


def create_customer(client: TestClient) -> dict[str, object]:
    user = create_user(client)
    response = client.post(
        "/customers",
        json={
            "user_id": user["id"],
            "external_customer_id": f"LIFE-{uuid4()}",
            "metadata_json": {},
        },
    )
    assert response.status_code == 201
    return response.json()


def create_ticket(client: TestClient) -> dict[str, object]:
    customer = create_customer(client)
    response = client.post(
        "/tickets",
        json={
            "customer_id": customer["id"],
            "subject": "Lifecycle integration ticket",
            "category": "general",
            "priority": "normal",
        },
    )
    assert response.status_code == 201
    ticket = response.json()
    conversation_response = client.post(
        "/conversations",
        json={"ticket_id": ticket["id"], "channel": "web_chat"},
    )
    assert conversation_response.status_code == 201
    return ticket


async def count_lifecycle_events(ticket_id: str, event_type: str) -> int:
    async with AsyncSessionLocal() as session:
        return int(
            await session.scalar(
                select(func.count())
                .select_from(TicketLifecycleEvent)
                .where(
                    TicketLifecycleEvent.ticket_id == ticket_id,
                    TicketLifecycleEvent.event_type == event_type,
                )
            )
            or 0
        )


async def count_confirmation_prompts(ticket_id: str) -> int:
    async with AsyncSessionLocal() as session:
        return int(
            await session.scalar(
                select(func.count())
                .select_from(Message)
                .join(Conversation, Message.conversation_id == Conversation.id)
                .where(
                    Conversation.ticket_id == ticket_id,
                    Message.content == "Did this resolve your issue?",
                )
            )
            or 0
        )


def test_supervisor_can_triage_ticket(client: TestClient) -> None:
    ticket = create_ticket(client)

    response = client.post(f"/tickets/{ticket['id']}/triage")

    assert response.status_code == 200
    assert response.json()["current_status"] == "triaged"
    assert response.json()["changed"] is True


def test_customer_cannot_triage_ticket(client: TestClient) -> None:
    ticket = create_ticket(client)
    customer = create_user(client)
    original_auth = client.headers.get("Authorization")
    client.headers.update(
        {"Authorization": f"Bearer {login_as(client, customer)}"}
    )

    response = client.post(f"/tickets/{ticket['id']}/start-work")

    assert response.status_code == 403
    if original_auth is not None:
        client.headers.update({"Authorization": original_auth})


def test_open_ticket_cannot_move_directly_to_in_progress_without_policy(
    client: TestClient,
) -> None:
    ticket = create_ticket(client)

    response = client.post(f"/tickets/{ticket['id']}/start-work")

    assert response.status_code == 409


def test_supervisor_can_resolve_close_and_reopen_ticket(
    client: TestClient,
) -> None:
    ticket = create_ticket(client)
    triage = client.post(f"/tickets/{ticket['id']}/triage")
    resolve = client.post(
        f"/tickets/{ticket['id']}/resolve",
        json={
            "resolution_code": "answered",
            "resolution_summary": "Answered the customer safely.",
        },
    )
    close = client.post(
        f"/tickets/{ticket['id']}/close",
        json={"closure_reason": "resolved_confirmed"},
    )
    reopen = client.post(
        f"/tickets/{ticket['id']}/reopen",
        json={"reason": "Customer returned."},
    )
    history = client.get(f"/tickets/{ticket['id']}/lifecycle/history")

    assert triage.status_code == 200
    assert resolve.status_code == 200
    assert close.status_code == 200
    assert reopen.status_code == 200
    assert reopen.json()["current_status"] == "open"
    assert history.status_code == 200
    assert len(history.json()) >= 4


def test_duplicate_resolve_same_payload_is_idempotent(
    client: TestClient,
) -> None:
    ticket = create_ticket(client)
    triage = client.post(f"/tickets/{ticket['id']}/triage")
    first = client.post(
        f"/tickets/{ticket['id']}/resolve",
        json={
            "resolution_code": "answered",
            "resolution_summary": "Answered the customer safely.",
        },
    )
    second = client.post(
        f"/tickets/{ticket['id']}/resolve",
        json={
            "resolution_code": "answered",
            "resolution_summary": "Answered the customer safely.",
        },
    )
    conflict = client.post(
        f"/tickets/{ticket['id']}/resolve",
        json={
            "resolution_code": "other",
            "resolution_summary": "A different resolution.",
        },
    )

    assert triage.status_code == 200
    assert first.status_code == 200
    assert first.json()["changed"] is True
    assert second.status_code == 200
    assert second.json()["changed"] is False
    assert conflict.status_code == 409
    assert client.portal.call(count_lifecycle_events, ticket["id"], "resolved") == 1
    assert client.portal.call(count_confirmation_prompts, ticket["id"]) == 1


def test_customer_cannot_read_internal_history(client: TestClient) -> None:
    ticket = create_ticket(client)
    customer = create_user(client)
    original_auth = client.headers.get("Authorization")
    client.headers.update(
        {"Authorization": f"Bearer {login_as(client, customer)}"}
    )

    response = client.get(f"/tickets/{ticket['id']}/lifecycle/history")

    assert response.status_code == 403
    if original_auth is not None:
        client.headers.update({"Authorization": original_auth})
