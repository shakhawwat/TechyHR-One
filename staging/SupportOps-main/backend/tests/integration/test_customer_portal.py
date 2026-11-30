from uuid import uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.customer_portal_claim import CustomerPortalClaim
from app.models.message import Message, MessageSenderType, MessageVisibility

from .test_support_requests import create_customer, create_order, create_user


PASSWORD = "StrongPassword123!"


async def login_headers(
    client: AsyncClient,
    *,
    email: str,
) -> dict[str, str]:
    response = await client.post(
        "/auth/login",
        data={
            "username": email,
            "password": PASSWORD,
        },
    )
    assert response.status_code == 200
    return {
        "Authorization": f"Bearer {response.json()['access_token']}",
    }


async def create_support_request(
    client: AsyncClient,
) -> dict[str, object]:
    customer_user = await create_user(
        client,
        email=f"portal-customer-{uuid4()}@example.com",
        full_name="Portal Customer",
    )
    customer = await create_customer(
        client,
        user_id=customer_user["id"],
    )
    order = await create_order(
        client,
        customer_id=customer["id"],
        order_number=f"ORD-{uuid4()}",
    )

    response = await client.post(
        "/support/requests",
        headers={"Idempotency-Key": f"portal-{uuid4()}"},
        json={
            "customer_email": customer_user["email"],
            "customer_name": "Portal Customer",
            "order_number": order["order_number"],
            "subject": "Need help with my delayed order",
            "category": "shipping",
            "message": "Please tell me where my package is.",
            "channel": "web",
        },
    )
    assert response.status_code == 201
    return {
        "customer_user": customer_user,
        "customer": customer,
        "order": order,
        "support_request": response.json(),
    }


@pytest.mark.asyncio
async def test_customer_portal_exchange_and_follow_up_flow(
    async_client: AsyncClient,
) -> None:
    seeded = await create_support_request(async_client)
    support_request = seeded["support_request"]

    exchange_response = await async_client.post(
        "/customer/portal/claims/exchange",
        json={"token": support_request["portal_claim_token"]},
    )
    assert exchange_response.status_code == 200
    exchange_payload = exchange_response.json()
    assert exchange_payload["ticket_id"] == support_request["ticket_id"]
    assert exchange_payload["redirect_url"] == (
        f"/support/tickets/{support_request['ticket_id']}"
    )
    assert exchange_payload["access_token"]

    customer_headers = {
        "Authorization": f"Bearer {exchange_payload['access_token']}",
    }

    second_exchange = await async_client.post(
        "/customer/portal/claims/exchange",
        json={"token": support_request["portal_claim_token"]},
    )
    assert second_exchange.status_code == 409

    list_response = await async_client.get(
        "/customer/tickets",
        headers=customer_headers,
    )
    assert list_response.status_code == 200
    list_payload = list_response.json()
    assert list_payload["total"] >= 1
    ticket_item = next(
        item
        for item in list_payload["items"]
        if item["ticket_id"] == support_request["ticket_id"]
    )
    assert ticket_item["safe_status_code"] in {
        "open",
        "in_progress",
        "waiting_for_you",
        "resolved",
        "closed",
    }
    assert ticket_item["last_message_preview"] == "Please tell me where my package is."

    detail_response = await async_client.get(
        f"/customer/tickets/{support_request['ticket_id']}",
        headers=customer_headers,
    )
    assert detail_response.status_code == 200
    detail_payload = detail_response.json()
    assert detail_payload["ticket_number"] == support_request["ticket_number"]
    assert detail_payload["conversation_id"] == support_request["conversation_id"]
    assert detail_payload["can_reply"] is True

    messages_response = await async_client.get(
        f"/customer/tickets/{support_request['ticket_id']}/messages",
        headers=customer_headers,
    )
    assert messages_response.status_code == 200
    messages_payload = messages_response.json()
    assert len(messages_payload["messages"]) == 1
    assert messages_payload["messages"][0]["sender_type"] == "customer"
    assert messages_payload["messages"][0]["content"] == "Please tell me where my package is."

    async with AsyncSessionLocal() as session:
        session.add(
            Message(
                conversation_id=support_request["conversation_id"],
                sender_id=None,
                sender_type=MessageSenderType.SYSTEM,
                visibility=MessageVisibility.STAFF_ONLY,
                content="Internal diagnostic note.",
                redacted_content=None,
                model_generated=False,
                message_metadata={"source": "test"},
            )
        )
        await session.commit()

    hidden_messages_response = await async_client.get(
        f"/customer/tickets/{support_request['ticket_id']}/messages",
        headers=customer_headers,
    )
    assert hidden_messages_response.status_code == 200
    hidden_messages = hidden_messages_response.json()["messages"]
    assert len(hidden_messages) == 1
    assert all(message["content"] != "Internal diagnostic note." for message in hidden_messages)

    follow_up_response = await async_client.post(
        f"/customer/tickets/{support_request['ticket_id']}/messages",
        headers=customer_headers,
        json={
            "content": "I also need an updated delivery estimate.",
            "idempotency_key": f"followup-{uuid4()}",
        },
    )
    assert follow_up_response.status_code == 201
    follow_up_payload = follow_up_response.json()
    assert follow_up_payload["ticket_id"] == support_request["ticket_id"]
    assert follow_up_payload["message"]["sender_type"] == "customer"
    assert follow_up_payload["message"]["content"] == (
        "I also need an updated delivery estimate."
    )

    async with AsyncSessionLocal() as session:
        saved_message = await session.scalar(
            select(Message).where(Message.id == follow_up_payload["message"]["message_id"])
        )
        assert saved_message is not None
        assert saved_message.visibility == MessageVisibility.CUSTOMER_VISIBLE


@pytest.mark.asyncio
async def test_customer_portal_follow_up_is_idempotent_and_updates_agent_ticket_list(
    async_client: AsyncClient,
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

    request_body = {
        "content": "Can you confirm the next update?",
        "idempotency_key": f"followup-{uuid4()}",
    }
    first = await async_client.post(
        f"/customer/tickets/{support_request['ticket_id']}/messages",
        headers=customer_headers,
        json=request_body,
    )
    second = await async_client.post(
        f"/customer/tickets/{support_request['ticket_id']}/messages",
        headers=customer_headers,
        json=request_body,
    )

    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["message"]["message_id"] == second.json()["message"]["message_id"]

    agent_user = await create_user(
        async_client,
        role="support_agent",
        email=f"agent-{uuid4()}@example.com",
        full_name="Assigned Agent",
    )
    assign_response = await async_client.patch(
        f"/tickets/{support_request['ticket_id']}",
        json={"assigned_to_id": agent_user["id"]},
    )
    assert assign_response.status_code == 200

    agent_headers = await login_headers(
        async_client,
        email=agent_user["email"],
    )
    ticket_list_response = await async_client.get(
        "/tickets",
        headers=agent_headers,
        params={"page_size": 100},
    )
    assert ticket_list_response.status_code == 200
    item = next(
        row
        for row in ticket_list_response.json()["items"]
        if row["id"] == support_request["ticket_id"]
    )
    assert item["needs_agent_response"] is True
    assert item["last_customer_message_at"] is not None
    assert item["last_message_preview"] == "Can you confirm the next update?"

    own_tickets = await async_client.get(
        "/customer/tickets",
        headers=customer_headers,
    )
    assert own_tickets.status_code == 200
    assert any(
        item["ticket_id"] == support_request["ticket_id"]
        for item in own_tickets.json()["items"]
    )


@pytest.mark.asyncio
async def test_customer_cannot_access_another_customers_ticket(
    async_client: AsyncClient,
) -> None:
    seeded = await create_support_request(async_client)
    support_request = seeded["support_request"]

    intruder = await create_user(
        async_client,
        email=f"intruder-{uuid4()}@example.com",
        full_name="Different Customer",
    )
    await create_customer(
        async_client,
        user_id=intruder["id"],
    )
    intruder_headers = await login_headers(
        async_client,
        email=intruder["email"],
    )

    response = await async_client.get(
        f"/customer/tickets/{support_request['ticket_id']}",
        headers=intruder_headers,
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_claim_exchange_marks_claim_used(
    async_client: AsyncClient,
) -> None:
    seeded = await create_support_request(async_client)
    support_request = seeded["support_request"]

    response = await async_client.post(
        "/customer/portal/claims/exchange",
        json={"token": support_request["portal_claim_token"]},
    )
    assert response.status_code == 200

    async with AsyncSessionLocal() as session:
        claim = await session.scalar(
            select(CustomerPortalClaim).where(
                CustomerPortalClaim.ticket_id == support_request["ticket_id"]
            )
        )
        assert claim is not None
        assert claim.used_at is not None
