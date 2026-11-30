from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.core.database import AsyncSessionLocal
from app.models.message_attachment import MessageAttachment
from app.models.ticket_attachment import TicketAttachment
from tests.integration.customer_portal_helpers import customer_portal_headers


PASSWORD = "StrongPassword123!"


def create_user(
    client: TestClient,
    *,
    role: str,
) -> dict[str, object]:
    response = client.post(
        "/users",
        json={
            "email": f"message-user-{uuid4()}@example.com",
            "password": PASSWORD,
            "full_name": "Message Test User",
            "role": role,
        },
    )

    assert response.status_code == 201
    return response.json()


def auth_headers(
    client: TestClient,
    user: dict[str, object],
) -> dict[str, str]:
    response = client.post(
        "/auth/login",
        data={
            "username": user["email"],
            "password": PASSWORD,
        },
    )

    assert response.status_code == 200

    return {
        "Authorization": (
            f"Bearer {response.json()['access_token']}"
        ),
    }


def create_support_context(
    client: TestClient,
) -> dict[str, dict[str, object]]:
    customer_user = create_user(
        client,
        role="customer",
    )

    customer_response = client.post(
        "/customers",
        json={
            "user_id": customer_user["id"],
            "external_customer_id": f"EXT-{uuid4()}",
            "metadata_json": {},
        },
    )

    assert customer_response.status_code == 201
    customer = customer_response.json()

    ticket_response = client.post(
        "/tickets",
        json={
            "customer_id": customer["id"],
            "subject": "Message test ticket",
            "category": "technical",
            "priority": "normal",
        },
    )

    assert ticket_response.status_code == 201
    ticket = ticket_response.json()

    conversation_response = client.post(
        "/conversations",
        json={
            "ticket_id": ticket["id"],
            "channel": "web_chat",
        },
    )

    assert conversation_response.status_code == 201

    return {
        "customer_user": customer_user,
        "customer": customer,
        "ticket": ticket,
        "conversation": conversation_response.json(),
    }


def test_customer_message_updates_conversation(
    client: TestClient,
) -> None:
    context = create_support_context(client)
    conversation = context["conversation"]
    customer_user = context["customer_user"]

    headers = auth_headers(
        client,
        customer_user,
    )

    create_response = client.post(
        "/messages",
        headers=headers,
        json={
            "conversation_id": conversation["id"],
            "sender_id": None,
            "sender_type": "customer",
            "content": "I still cannot access my account.",
            "model_generated": False,
            "message_metadata": {
                "source": "integration-test",
            },
        },
    )

    assert create_response.status_code == 201

    message = create_response.json()

    assert message["sender_id"] == customer_user["id"]
    assert message["sender_type"] == "customer"

    conversation_response = client.get(
        f"/conversations/{conversation['id']}",
        headers=headers,
    )

    assert conversation_response.status_code == 200
    assert conversation_response.json()["last_message_at"] is not None
    assert len(conversation_response.json()["messages"]) == 1


async def count_ticket_evidence_for_source(
    *,
    ticket_id: str,
    source_message_attachment_id: str,
) -> int:
    async with AsyncSessionLocal() as session:
        return int(
            await session.scalar(
                select(func.count())
                .select_from(TicketAttachment)
                .where(
                    TicketAttachment.ticket_id == ticket_id,
                    TicketAttachment.source_message_attachment_id
                    == source_message_attachment_id,
                )
            )
            or 0
        )


async def replay_ticket_evidence_insert(
    *,
    ticket_id: str,
    message_id: str,
    source_message_attachment_id: str,
) -> None:
    async with AsyncSessionLocal() as session:
        source_attachment = await session.get(
            MessageAttachment,
            source_message_attachment_id,
        )
        assert source_attachment is not None

        statement = (
            pg_insert(TicketAttachment)
            .values(
                ticket_id=ticket_id,
                message_id=message_id,
                source_message_attachment_id=source_message_attachment_id,
                uploaded_by_user_id=source_attachment.uploader_user_id,
                storage_key=source_attachment.storage_key,
                file_name=source_attachment.file_name,
                content_type=source_attachment.content_type,
                file_size_bytes=source_attachment.file_size_bytes,
                visibility="customer_visible",
            )
            .on_conflict_do_nothing(
                constraint=(
                    "uq_ticket_attachments_ticket_source_message_attachment"
                )
            )
        )
        await session.execute(statement)
        await session.commit()


async def create_ticket_attachment_row(
    *,
    ticket_id: str,
    visibility: str,
    file_name: str,
) -> str:
    async with AsyncSessionLocal() as session:
        attachment = TicketAttachment(
            ticket_id=ticket_id,
            message_id=None,
            source_message_attachment_id=None,
            uploaded_by_user_id=None,
            storage_key=f"evidence/{uuid4()}",
            file_name=file_name,
            content_type="text/plain",
            file_size_bytes=12,
            visibility=visibility,
        )
        session.add(attachment)
        await session.commit()
        await session.refresh(attachment)
        return str(attachment.id)


def test_message_attachment_creates_idempotent_ticket_evidence(
    client: TestClient,
) -> None:
    context = create_support_context(client)
    conversation = context["conversation"]
    ticket = context["ticket"]
    customer_user = context["customer_user"]

    headers = auth_headers(
        client,
        customer_user,
    )

    create_response = client.post(
        "/messages",
        headers=headers,
        json={
            "conversation_id": conversation["id"],
            "sender_id": None,
            "sender_type": "customer",
            "visibility": "customer_visible",
            "content": "Here is a photo of the damaged item.",
            "model_generated": False,
            "message_metadata": {
                "source": "integration-test",
            },
            "attachments": [
                {
                    "storage_key": f"uploads/{uuid4()}/damage.jpg",
                    "file_name": "damage.jpg",
                    "content_type": "image/jpeg",
                    "file_size_bytes": 12345,
                },
            ],
        },
    )

    assert create_response.status_code == 201
    message = create_response.json()
    source_attachment_id = message["attachments"][0]["id"]

    evidence_response = client.get(
        f"/tickets/{ticket['id']}/attachments",
    )
    assert evidence_response.status_code == 200
    evidence = evidence_response.json()
    assert len(evidence) == 1
    assert evidence[0]["ticket_id"] == ticket["id"]
    assert evidence[0]["message_id"] == message["id"]
    assert evidence[0]["source_message_attachment_id"] == source_attachment_id

    assert (
        client.portal.call(
            count_ticket_evidence_for_source,
            ticket_id=ticket["id"],
            source_message_attachment_id=source_attachment_id,
        )
        == 1
    )

    for _ in range(2):
        client.portal.call(
            replay_ticket_evidence_insert,
            ticket_id=ticket["id"],
            message_id=message["id"],
            source_message_attachment_id=source_attachment_id,
        )

    assert (
        client.portal.call(
            count_ticket_evidence_for_source,
            ticket_id=ticket["id"],
            source_message_attachment_id=source_attachment_id,
        )
        == 1
    )


def test_customer_attachment_privacy_boundary(client: TestClient) -> None:
    context = create_support_context(client)
    ticket = context["ticket"]
    conversation = context["conversation"]
    customer = context["customer"]
    customer_user = context["customer_user"]
    customer_headers = auth_headers(client, customer_user)
    customer_portal = customer_portal_headers(
        client,
        customer_id=customer["id"],
        ticket_id=ticket["id"],
        conversation_id=conversation["id"],
    )
    client.portal.call(
        create_ticket_attachment_row,
        ticket_id=ticket["id"],
        visibility="staff_only",
        file_name="internal-diagnostic.txt",
    )
    visible_id = client.portal.call(
        create_ticket_attachment_row,
        ticket_id=ticket["id"],
        visibility="customer_visible",
        file_name="customer-photo.txt",
    )

    generic = client.get(
        f"/tickets/{ticket['id']}/attachments",
        headers=customer_headers,
    )
    customer_visible = client.get(
        f"/customer/tickets/{ticket['id']}/attachments",
        headers=customer_portal,
    )
    other_context = create_support_context(client)
    other_portal = customer_portal_headers(
        client,
        customer_id=other_context["customer"]["id"],
        ticket_id=other_context["ticket"]["id"],
        conversation_id=other_context["conversation"]["id"],
    )
    unrelated = client.get(
        f"/customer/tickets/{ticket['id']}/attachments",
        headers=other_portal,
    )
    staff = client.get(f"/tickets/{ticket['id']}/attachments")

    assert generic.status_code == 403
    assert customer_visible.status_code == 200
    customer_payload = customer_visible.json()
    assert [item["id"] for item in customer_payload] == [visible_id]
    assert customer_payload[0]["file_name"] == "customer-photo.txt"
    assert all(item["visibility"] == "customer_visible" for item in customer_payload)
    assert unrelated.status_code == 404
    assert staff.status_code == 200
    staff_names = {item["file_name"] for item in staff.json()}
    assert "internal-diagnostic.txt" in staff_names
    assert "customer-photo.txt" in staff_names


def test_assigned_support_agent_can_send_message(
    client: TestClient,
) -> None:
    context = create_support_context(client)
    conversation = context["conversation"]
    ticket = context["ticket"]

    support_agent = create_user(
        client,
        role="support_agent",
    )

    assignment_response = client.patch(
        f"/tickets/{ticket['id']}",
        json={
            "assigned_to_id": support_agent["id"],
        },
    )

    assert assignment_response.status_code == 200

    headers = auth_headers(
        client,
        support_agent,
    )

    response = client.post(
        "/messages",
        headers=headers,
        json={
            "conversation_id": conversation["id"],
            "sender_id": None,
            "sender_type": "support_agent",
            "content": "I am checking the account now.",
            "model_generated": False,
            "message_metadata": {},
        },
    )

    assert response.status_code == 201
    assert response.json()["sender_id"] == support_agent["id"]


def test_unassigned_support_agent_cannot_send_message(
    client: TestClient,
) -> None:
    context = create_support_context(client)

    support_agent = create_user(
        client,
        role="support_agent",
    )

    headers = auth_headers(
        client,
        support_agent,
    )

    response = client.post(
        "/messages",
        headers=headers,
        json={
            "conversation_id": context["conversation"]["id"],
            "sender_type": "support_agent",
            "content": "Unauthorized support reply.",
            "model_generated": False,
            "message_metadata": {},
        },
    )

    assert response.status_code == 403


def test_ai_message_requires_model_generated_flag(
    client: TestClient,
) -> None:
    context = create_support_context(client)
    conversation = context["conversation"]

    invalid_response = client.post(
        "/messages",
        json={
            "conversation_id": conversation["id"],
            "sender_id": None,
            "sender_type": "ai_agent",
            "content": "Generated support response.",
            "model_generated": False,
            "message_metadata": {},
        },
    )

    assert invalid_response.status_code == 422

    valid_response = client.post(
        "/messages",
        json={
            "conversation_id": conversation["id"],
            "sender_id": None,
            "sender_type": "ai_agent",
            "content": "Generated support response.",
            "model_generated": True,
            "message_metadata": {
                "model": "test-model",
            },
        },
    )

    assert valid_response.status_code == 201


def test_customer_cannot_impersonate_another_sender(
    client: TestClient,
) -> None:
    context = create_support_context(client)

    other_customer = create_user(
        client,
        role="customer",
    )

    headers = auth_headers(
        client,
        context["customer_user"],
    )

    response = client.post(
        "/messages",
        headers=headers,
        json={
            "conversation_id": context["conversation"]["id"],
            "sender_id": other_customer["id"],
            "sender_type": "customer",
            "content": "Impersonated message.",
            "model_generated": False,
            "message_metadata": {},
        },
    )

    assert response.status_code == 403
    assert response.json() == {
        "detail": "You cannot send a message as another user.",
    }


def test_missing_conversation_returns_404(
    client: TestClient,
) -> None:
    response = client.post(
        "/messages",
        json={
            "conversation_id": str(uuid4()),
            "sender_id": None,
            "sender_type": "system",
            "content": "System event.",
            "model_generated": False,
            "message_metadata": {},
        },
    )

    assert response.status_code == 404


def test_customer_can_retrieve_own_visible_message_from_general_endpoint(
    client: TestClient,
) -> None:
    context = create_support_context(client)
    customer_user = context["customer_user"]
    headers = auth_headers(client, customer_user)

    create_response = client.post(
        "/messages",
        headers=headers,
        json={
            "conversation_id": context["conversation"]["id"],
            "sender_type": "customer",
            "content": "Customer-visible update.",
            "model_generated": False,
            "message_metadata": {"internal": "must not leak"},
        },
    )
    assert create_response.status_code == 201
    message_id = create_response.json()["id"]

    detail_response = client.get(
        f"/messages/{message_id}",
        headers=headers,
    )

    assert detail_response.status_code == 200
    payload = detail_response.json()
    assert payload["content"] == "Customer-visible update."
    assert payload["visibility"] == "customer_visible"
    assert payload["message_metadata"] == {}
    assert payload["redacted_content"] is None


def test_customer_cannot_retrieve_own_staff_only_message(
    client: TestClient,
) -> None:
    context = create_support_context(client)
    customer_headers = auth_headers(client, context["customer_user"])

    staff_only = client.post(
        "/messages",
        json={
            "conversation_id": context["conversation"]["id"],
            "sender_type": "system",
            "visibility": "staff_only",
            "content": "Internal routing notes.",
            "model_generated": False,
            "message_metadata": {"routing": "supervisor-only"},
        },
    )
    assert staff_only.status_code == 201

    response = client.get(
        f"/messages/{staff_only.json()['id']}",
        headers=customer_headers,
    )

    assert response.status_code == 404


def test_customer_general_list_filters_staff_only_messages(
    client: TestClient,
) -> None:
    context = create_support_context(client)
    customer_headers = auth_headers(client, context["customer_user"])

    visible = client.post(
        "/messages",
        headers=customer_headers,
        json={
            "conversation_id": context["conversation"]["id"],
            "sender_type": "customer",
            "content": "Visible message.",
            "model_generated": False,
            "message_metadata": {"source": "customer-ui"},
        },
    )
    assert visible.status_code == 201

    staff_only = client.post(
        "/messages",
        json={
            "conversation_id": context["conversation"]["id"],
            "sender_type": "system",
            "visibility": "staff_only",
            "content": "Staff-only message.",
            "model_generated": False,
            "message_metadata": {"secret": "nope"},
        },
    )
    assert staff_only.status_code == 201

    response = client.get(
        f"/messages/conversation/{context['conversation']['id']}",
        headers=customer_headers,
    )

    assert response.status_code == 200
    messages = response.json()
    assert [message["id"] for message in messages] == [visible.json()["id"]]
    assert messages[0]["message_metadata"] == {}


def test_customer_cannot_retrieve_another_customers_message(
    client: TestClient,
) -> None:
    first = create_support_context(client)
    second = create_support_context(client)

    first_headers = auth_headers(client, first["customer_user"])
    second_headers = auth_headers(client, second["customer_user"])

    second_message = client.post(
        "/messages",
        headers=second_headers,
        json={
            "conversation_id": second["conversation"]["id"],
            "sender_type": "customer",
            "content": "Other customer content.",
            "model_generated": False,
            "message_metadata": {},
        },
    )
    assert second_message.status_code == 201

    response = client.get(
        f"/messages/{second_message.json()['id']}",
        headers=first_headers,
    )

    assert response.status_code == 404


def test_staff_can_retrieve_authorized_internal_message(
    client: TestClient,
) -> None:
    context = create_support_context(client)

    staff_only = client.post(
        "/messages",
        json={
            "conversation_id": context["conversation"]["id"],
            "sender_type": "system",
            "visibility": "staff_only",
            "content": "Internal routing notes.",
            "model_generated": False,
            "message_metadata": {"routing": "supervisor-only"},
        },
    )
    assert staff_only.status_code == 201

    response = client.get(f"/messages/{staff_only.json()['id']}")

    assert response.status_code == 200
    payload = response.json()
    assert payload["content"] == "Internal routing notes."
    assert payload["message_metadata"] == {"routing": "supervisor-only"}
