from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.conversation import Conversation
from app.models.ticket import Ticket
from app.services.entitlements import EntitlementService
from app.services.conversation_runtime import ConversationRuntimeService


def create_customer(
    client: TestClient,
    *,
    headers: dict[str, str] | None = None,
) -> dict[str, object]:
    request_kwargs = {"headers": headers} if headers is not None else {}
    user_response = client.post(
        "/users",
        json={
            "email": f"conversation-user-{uuid4()}@example.com",
            "password": "StrongPassword123!",
            "full_name": "Conversation Test Customer",
            "role": "customer",
        },
        **request_kwargs,
    )

    assert user_response.status_code == 201
    user = user_response.json()

    customer_response = client.post(
        "/customers",
        json={
            "user_id": user["id"],
            "external_customer_id": f"EXT-{uuid4()}",
            "metadata_json": {},
        },
        **request_kwargs,
    )

    assert customer_response.status_code == 201
    return customer_response.json()


def create_ticket(
    client: TestClient,
    *,
    headers: dict[str, str] | None = None,
) -> dict[str, object]:
    request_kwargs = {"headers": headers} if headers is not None else {}
    customer = create_customer(client, headers=headers)

    ticket_response = client.post(
        "/tickets",
        json={
            "customer_id": customer["id"],
            "subject": "Conversation test ticket",
            "category": "general",
            "priority": "normal",
        },
        **request_kwargs,
    )

    assert ticket_response.status_code == 201
    return ticket_response.json()


def create_user(
    client: TestClient,
    *,
    role: str,
    headers: dict[str, str] | None = None,
) -> dict[str, object]:
    request_kwargs = {"headers": headers} if headers is not None else {}
    response = client.post(
        "/users",
        json={
            "email": f"conversation-staff-{uuid4()}@example.com",
            "password": "StrongPassword123!",
            "full_name": "Sarah Support",
            "role": role,
        },
        **request_kwargs,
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
            "password": "StrongPassword123!",
        },
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def create_conversation(
    client: TestClient,
    *,
    support_channel_id: str | None = None,
    headers: dict[str, str] | None = None,
) -> dict[str, object]:
    request_kwargs = {"headers": headers} if headers is not None else {}
    ticket = create_ticket(client, headers=headers)
    payload = {
        "ticket_id": ticket["id"],
        "channel": "web_chat",
    }
    if support_channel_id is not None:
        payload["support_channel_id"] = support_channel_id
    response = client.post(
        "/conversations",
        json=payload,
        **request_kwargs,
    )
    assert response.status_code == 201, response.text
    return {
        "ticket": ticket,
        "conversation": response.json(),
    }


def configure_ai(client: TestClient) -> None:
    workspace_response = client.patch(
        "/workspace/ai-configuration",
        json={"ai_enabled": True},
    )
    assert workspace_response.status_code == 200, workspace_response.text
    response = client.patch(
        "/ai/configuration",
        json={
            "display_name": "SupGent AI",
            "enabled_for_new_conversations": True,
            "default_autonomy_level": "approval_gated",
            "tone": "professional",
            "primary_language": "English",
            "response_style": "concise",
            "require_citations_when_available": True,
            "max_tool_iterations": 5,
            "max_runtime_seconds": 60,
            "allow_proactive_messages": False,
        },
    )
    assert response.status_code == 200, response.text


def create_workspace_headers(
    client: TestClient,
) -> dict[str, str]:
    owner = create_user(client, role="administrator")
    headers = auth_headers(client, owner)
    workspace = client.post(
        "/workspaces",
        headers=headers,
        json={"name": f"Conversation Tenant {uuid4().hex[:8]}"},
    )
    assert workspace.status_code == 201, workspace.text
    return {
        **headers,
        "X-Tenant-ID": workspace.json()["tenant"]["id"],
    }


def test_create_get_list_and_update_conversation(
    client: TestClient,
) -> None:
    ticket = create_ticket(client)

    create_response = client.post(
        "/conversations",
        json={
            "ticket_id": ticket["id"],
            "channel": "web_chat",
        },
    )

    assert create_response.status_code == 201

    conversation = create_response.json()

    assert conversation["ticket_id"] == ticket["id"]
    assert conversation["status"] == "active"
    assert conversation["channel"] == "web_chat"
    assert conversation["last_message_at"] is None
    assert conversation["owner"]["type"] == "unassigned"
    assert conversation["runtime_state"] == "active"
    assert conversation["ai_assistance_available"] is True
    assert conversation["handoff"]["pending"] is False
    assert conversation["messages"] == []

    conversation_id = conversation["id"]

    get_response = client.get(
        f"/conversations/{conversation_id}",
    )

    assert get_response.status_code == 200
    assert get_response.json()["id"] == conversation_id
    assert get_response.json()["messages"] == []

    list_response = client.get(
        f"/conversations/ticket/{ticket['id']}",
    )

    assert list_response.status_code == 200
    assert len(list_response.json()) == 1
    assert list_response.json()[0]["id"] == conversation_id

    update_response = client.patch(
        f"/conversations/{conversation_id}",
        json={
            "status": "paused",
        },
    )

    assert update_response.status_code == 200
    assert update_response.json()["status"] == "paused"
    assert update_response.json()["messages"] == []


def test_multiple_conversations_can_belong_to_ticket(
    client: TestClient,
) -> None:
    ticket = create_ticket(client)

    first_response = client.post(
        "/conversations",
        json={
            "ticket_id": ticket["id"],
            "channel": "web_chat",
        },
    )

    second_response = client.post(
        "/conversations",
        json={
            "ticket_id": ticket["id"],
            "channel": "email",
        },
    )

    assert first_response.status_code == 201
    assert second_response.status_code == 201

    list_response = client.get(
        f"/conversations/ticket/{ticket['id']}",
    )

    assert list_response.status_code == 200
    assert len(list_response.json()) == 2

    channels = {
        conversation["channel"]
        for conversation in list_response.json()
    }

    assert channels == {
        "web_chat",
        "email",
    }


def test_conversation_for_missing_ticket_returns_404(
    client: TestClient,
) -> None:
    response = client.post(
        "/conversations",
        json={
            "ticket_id": str(uuid4()),
            "channel": "web_chat",
        },
    )

    assert response.status_code == 404
    assert response.json() == {
        "detail": "Ticket not found.",
    }


def test_missing_conversation_returns_404(
    client: TestClient,
) -> None:
    response = client.get(
        f"/conversations/{uuid4()}",
    )

    assert response.status_code == 404
    assert response.json() == {
        "detail": "Conversation not found.",
    }


def test_human_takeover_changes_owner_state_and_preserves_history(
    client: TestClient,
) -> None:
    seeded = create_conversation(client)
    ticket = seeded["ticket"]
    conversation = seeded["conversation"]
    agent = create_user(client, role="support_agent")
    agent_headers = auth_headers(client, agent)

    denied = client.post(
        f"/conversations/{conversation['id']}/take-over",
        headers=agent_headers,
    )
    assert denied.status_code == 403

    assigned = client.patch(
        f"/tickets/{ticket['id']}",
        json={"assigned_to_id": agent["id"]},
    )
    assert assigned.status_code == 200, assigned.text

    message = client.post(
        "/messages",
        json={
            "conversation_id": conversation["id"],
            "sender_type": "system",
            "content": "Existing timeline item.",
        },
    )
    assert message.status_code == 201, message.text

    taken = client.post(
        f"/conversations/{conversation['id']}/take-over",
        headers=agent_headers,
    )
    assert taken.status_code == 200, taken.text
    payload = taken.json()["conversation"]
    assert payload["owner"]["type"] == "human"
    assert payload["owner"]["user_id"] == agent["id"]
    assert payload["runtime_state"] == "human_working"
    assert len(payload["messages"]) >= 2


def test_customer_cannot_take_over_conversation(
    client: TestClient,
) -> None:
    seeded = create_conversation(client)
    customer = create_user(client, role="customer")
    headers = auth_headers(client, customer)

    response = client.post(
        f"/conversations/{seeded['conversation']['id']}/take-over",
        headers=headers,
    )

    assert response.status_code == 403


def test_other_tenant_cannot_take_over_conversation(
    client: TestClient,
) -> None:
    tenant_b_headers = create_workspace_headers(client)
    seeded = create_conversation(client)

    response = client.post(
        f"/conversations/{seeded['conversation']['id']}/take-over",
        headers=tenant_b_headers,
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "Conversation not found."}


def test_hand_back_to_ai_succeeds_and_workspace_shutdown_blocks(
    client: TestClient,
) -> None:
    configure_ai(client)
    seeded = create_conversation(client)
    conversation_id = seeded["conversation"]["id"]

    taken = client.post(
        f"/conversations/{conversation_id}/take-over",
    )
    assert taken.status_code == 200, taken.text

    handed_back = client.post(
        f"/conversations/{conversation_id}/hand-back-to-ai",
    )
    assert handed_back.status_code == 200, handed_back.text
    assert handed_back.json()["conversation"]["owner"]["type"] == "ai"
    assert handed_back.json()["conversation"]["runtime_state"] == "ai_working"

    taken_again = client.post(
        f"/conversations/{conversation_id}/take-over",
    )
    assert taken_again.status_code == 200, taken_again.text
    disabled = client.patch(
        "/workspace/ai-configuration",
        json={"ai_enabled": False},
    )
    assert disabled.status_code == 200, disabled.text
    blocked = client.post(
        f"/conversations/{conversation_id}/hand-back-to-ai",
    )
    assert blocked.status_code == 422
    assert blocked.json()["detail"] == "workspace_ai_disabled"


def test_disconnected_channel_blocks_hand_back_to_ai(
    client: TestClient,
) -> None:
    configure_ai(client)
    channel = client.post(
        "/channels",
        json={"type": "web_chat", "name": "Disconnected Runtime Chat"},
    )
    assert channel.status_code == 201, channel.text
    seeded = create_conversation(
        client,
        support_channel_id=channel.json()["id"],
    )
    conversation_id = seeded["conversation"]["id"]

    taken = client.post(
        f"/conversations/{conversation_id}/take-over",
    )
    assert taken.status_code == 200, taken.text
    blocked = client.post(
        f"/conversations/{conversation_id}/hand-back-to-ai",
    )

    assert blocked.status_code == 422
    assert blocked.json()["detail"] == "channel_not_connected"


def test_plan_restriction_blocks_hand_back_to_ai(
    client: TestClient,
    monkeypatch,
) -> None:
    configure_ai(client)
    seeded = create_conversation(client)
    conversation_id = seeded["conversation"]["id"]
    taken = client.post(
        f"/conversations/{conversation_id}/take-over",
    )
    assert taken.status_code == 200, taken.text
    monkeypatch.setattr(
        EntitlementService,
        "is_entitled",
        staticmethod(lambda subscription, capability: False),
    )

    blocked = client.post(
        f"/conversations/{conversation_id}/hand-back-to-ai",
    )

    assert blocked.status_code == 422
    assert blocked.json()["detail"] == "plan_restricted"


def test_runtime_handoff_preserves_reason_and_target_queue(
    client: TestClient,
) -> None:
    seeded = create_conversation(client)
    conversation_id = seeded["conversation"]["id"]
    queue = client.get("/assignments/queues").json()[0]

    async def request_handoff() -> dict[str, object]:
        async with AsyncSessionLocal() as session:
            conversation = await session.scalar(
                select(Conversation).where(
                    Conversation.id == conversation_id
                )
            )
            assert conversation is not None
            ticket = await session.get(Ticket, conversation.ticket_id)
            assert ticket is not None
            await ConversationRuntimeService(session).request_handoff(
                conversation_id=conversation.id,
                tenant_id=ticket.tenant_id,
                reason="approval_required",
                target_queue_id=UUID(queue["id"]),
            )
            await session.refresh(conversation)
            return {
                "runtime_state": conversation.runtime_state.value,
                "owner_type": conversation.owner_type.value,
                "handoff_reason": conversation.handoff_reason,
                "handoff_target_queue_id": str(
                    conversation.handoff_target_queue_id
                ),
                "handoff_requested_at": conversation.handoff_requested_at,
            }

    result = client.portal.call(request_handoff)

    assert result["runtime_state"] == "handoff_pending"
    assert result["owner_type"] == "unassigned"
    assert result["handoff_reason"] == "approval_required"
    assert result["handoff_target_queue_id"] == queue["id"]
    assert result["handoff_requested_at"] is not None


def test_conversation_workspace_contract_exposes_runtime_context(
    client: TestClient,
) -> None:
    seeded = create_conversation(client)
    conversation_id = seeded["conversation"]["id"]
    ticket_id = seeded["ticket"]["id"]
    taken = client.post(
        f"/conversations/{conversation_id}/take-over",
    )
    assert taken.status_code == 200

    workspace = client.get(f"/tickets/{ticket_id}/workspace")

    assert workspace.status_code == 200, workspace.text
    conversation = workspace.json()["conversation"]
    assert conversation["owner"]["type"] == "human"
    assert conversation["runtime_state"] == "human_working"
    assert conversation["ai_assistance_available"] is True
    assert workspace.json()["handoff_context"] is not None
