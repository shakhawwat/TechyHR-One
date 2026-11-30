from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4
import pytest
from httpx import AsyncClient

from app.core.database import AsyncSessionLocal
from app.models.agent_run import AgentRun, AgentRunStatus
from app.models.approval_request import ApprovalRequest, ApprovalStatus
from app.models.ticket import Ticket, TicketStatus

PASSWORD = "StrongPassword123!"


async def async_create_user(
    client: AsyncClient,
    *,
    role: str,
) -> dict[str, object]:
    response = await client.post(
        "/users",
        json={
            "email": f"approval-{uuid4()}@example.com",
            "password": PASSWORD,
            "full_name": "Approval Test User",
            "role": role,
        },
    )

    assert response.status_code == 201
    return response.json()


async def async_auth_headers(
    client: AsyncClient,
    user: dict[str, object],
) -> dict[str, str]:
    response = await client.post(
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


async def create_ticket_with_context(client: AsyncClient, *, subject: str) -> dict[str, object]:
    customer_user = await async_create_user(client, role="customer")
    customer_response = await client.post(
        "/customers",
        json={
            "user_id": customer_user["id"],
            "external_customer_id": f"TICKET-LIST-{customer_user['id']}",
            "metadata_json": {},
        },
    )
    assert customer_response.status_code == 201
    customer = customer_response.json()

    ticket_response = await client.post(
        "/tickets",
        json={
            "customer_id": customer["id"],
            "subject": subject,
            "category": "payment",
            "priority": "high",
        },
    )
    assert ticket_response.status_code == 201
    ticket = ticket_response.json()

    conversation_response = await client.post(
        "/conversations",
        json={"ticket_id": ticket["id"], "channel": "web_chat"},
    )
    assert conversation_response.status_code == 201
    conversation = conversation_response.json()

    headers = await async_auth_headers(client, customer_user)
    message_response = await client.post(
        "/messages",
        headers=headers,
        json={
            "conversation_id": conversation["id"],
            "sender_type": "customer",
            "content": "Need help with an escalation-sensitive case.",
            "model_generated": False,
            "message_metadata": {},
        },
    )
    assert message_response.status_code == 201
    message = message_response.json()

    return {
        "ticket": ticket,
        "conversation": conversation,
        "customer_user": customer_user,
        "message": message,
    }


async def post_support_reply(
    client: AsyncClient,
    *,
    ticket_id: str,
    conversation_id: str,
    content: str,
) -> dict[str, object]:
    support_agent = await async_create_user(
        client,
        role="support_agent",
    )
    assignment_response = await client.patch(
        f"/tickets/{ticket_id}",
        json={
            "assigned_to_id": support_agent["id"],
        },
    )
    assert assignment_response.status_code == 200

    headers = await async_auth_headers(client, support_agent)
    response = await client.post(
        "/messages",
        headers=headers,
        json={
            "conversation_id": conversation_id,
            "sender_type": "support_agent",
            "content": content,
            "model_generated": False,
            "message_metadata": {},
        },
    )
    assert response.status_code == 201
    return response.json()


async def seed_sla_run(
    *,
    ticket_id: str,
    conversation_id: str,
    message_id: str,
    due_at: datetime | None,
    sla_minutes: int | None,
    ticket_status: str | None = None,
) -> None:
    async with AsyncSessionLocal() as session:
        run = AgentRun(
            ticket_id=UUID(ticket_id),
            conversation_id=UUID(conversation_id),
            triggering_message_id=UUID(message_id),
            status=AgentRunStatus.WAITING_FOR_APPROVAL,
            intent="payment_issue",
            requires_approval=True,
            state_json={
                "requires_human_handoff": True,
                "sla_minutes": sla_minutes,
                "sla_due_at": due_at.isoformat() if due_at else None,
                "escalation_priority": "high",
            },
        )
        session.add(run)
        await session.flush()
        session.add(
            ApprovalRequest(
                agent_run_id=run.id,
                requested_by_id=None,
                status=ApprovalStatus.PENDING,
                reason="Escalation requires review.",
                draft_content="Draft",
                approval_metadata={
                    "action_type": "escalation_handoff",
                },
            )
        )
        if ticket_status is not None:
            ticket = await session.get(Ticket, UUID(ticket_id))
            if ticket is not None:
                ticket.status = TicketStatus(ticket_status)
                if ticket_status == TicketStatus.RESOLVED.value:
                    ticket.resolved_at = datetime.now(timezone.utc)
        await session.commit()


@pytest.mark.asyncio
async def test_admin_can_list_tickets(async_client: AsyncClient):
    response = await async_client.get("/tickets")

    assert response.status_code == 200
    payload = response.json()
    assert set(payload) == {
        "items",
        "page",
        "page_size",
        "total",
        "total_pages",
    }
    assert payload["page"] == 1
    assert payload["page_size"] == 25
    assert isinstance(payload["items"], list)


@pytest.mark.asyncio
async def test_ticket_list_caps_page_size(async_client: AsyncClient):
    response = await async_client.get("/tickets", params={"page_size": 101})

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_ticket_list_response_omits_sensitive_content(async_client: AsyncClient):
    response = await async_client.get("/tickets")

    assert response.status_code == 200
    for item in response.json()["items"]:
        assert "summary" not in item
        assert "message" not in item
        assert "metadata_json" not in item


@pytest.mark.asyncio
async def test_ticket_list_populates_sla_states(async_client: AsyncClient):
    suffix = str(uuid4())
    no_sla_subject = f"No SLA ticket {suffix}"
    healthy_subject = f"Healthy SLA ticket {suffix}"
    warning_subject = f"Warning SLA ticket {suffix}"
    breached_subject = f"Breached SLA ticket {suffix}"
    resolved_subject = f"Resolved SLA ticket {suffix}"

    await create_ticket_with_context(async_client, subject=no_sla_subject)
    healthy = await create_ticket_with_context(async_client, subject=healthy_subject)
    warning = await create_ticket_with_context(async_client, subject=warning_subject)
    breached = await create_ticket_with_context(async_client, subject=breached_subject)
    resolved = await create_ticket_with_context(async_client, subject=resolved_subject)
    now = datetime.now(timezone.utc)

    await seed_sla_run(
        ticket_id=healthy["ticket"]["id"],
        conversation_id=healthy["conversation"]["id"],
        message_id=healthy["message"]["id"],
        due_at=now + timedelta(minutes=45),
        sla_minutes=60,
    )
    await seed_sla_run(
        ticket_id=warning["ticket"]["id"],
        conversation_id=warning["conversation"]["id"],
        message_id=warning["message"]["id"],
        due_at=now + timedelta(minutes=10),
        sla_minutes=60,
    )
    await seed_sla_run(
        ticket_id=breached["ticket"]["id"],
        conversation_id=breached["conversation"]["id"],
        message_id=breached["message"]["id"],
        due_at=now - timedelta(minutes=5),
        sla_minutes=60,
    )
    await seed_sla_run(
        ticket_id=resolved["ticket"]["id"],
        conversation_id=resolved["conversation"]["id"],
        message_id=resolved["message"]["id"],
        due_at=now - timedelta(minutes=5),
        sla_minutes=60,
        ticket_status=TicketStatus.RESOLVED.value,
    )

    response = await async_client.get("/tickets", params={"page_size": 100})

    assert response.status_code == 200
    items = {
        item["subject"]: item
        for item in response.json()["items"]
    }
    assert items[no_sla_subject]["sla_state"] == "not_tracked"
    assert items[healthy_subject]["sla_state"] == "healthy"
    assert items[warning_subject]["sla_state"] == "warning"
    assert items[breached_subject]["sla_state"] == "breached"
    assert items[resolved_subject]["sla_state"] == "resolved"


@pytest.mark.asyncio
async def test_ticket_list_pagination_and_filters_remain_stable_with_sla_fields(async_client: AsyncClient):
    first = await create_ticket_with_context(async_client, subject="Pagination One")
    await create_ticket_with_context(async_client, subject="Pagination Two")
    now = datetime.now(timezone.utc)
    await seed_sla_run(
        ticket_id=first["ticket"]["id"],
        conversation_id=first["conversation"]["id"],
        message_id=first["message"]["id"],
        due_at=now + timedelta(minutes=5),
        sla_minutes=60,
    )

    response = await async_client.get(
        "/tickets",
        params={
            "page_size": 1,
            "search": "Pagination",
            "sort_by": "created_at",
            "sort_order": "desc",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["page"] == 1
    assert payload["page_size"] == 1
    assert payload["total"] >= 2
    assert payload["total_pages"] >= 2
    assert len(payload["items"]) == 1


@pytest.mark.asyncio
async def test_ticket_list_returns_customer_message_preview_and_activity(async_client: AsyncClient):
    suffix = str(uuid4())
    subject = f"Customer preview {suffix}"
    context = await create_ticket_with_context(async_client, subject=subject)

    response = await async_client.get("/tickets", params={"page_size": 100})

    assert response.status_code == 200
    item = next(
        entry
        for entry in response.json()["items"]
        if entry["id"] == context["ticket"]["id"]
    )
    assert item["last_customer_message_at"] is not None
    assert item["last_message_at"] is not None
    assert item["last_message_preview"] == "Need help with an escalation-sensitive case."
    assert item["needs_agent_response"] is True


@pytest.mark.asyncio
async def test_ticket_list_clears_needs_response_after_agent_reply(async_client: AsyncClient):
    suffix = str(uuid4())
    subject = f"Agent reply clears {suffix}"
    context = await create_ticket_with_context(async_client, subject=subject)

    await post_support_reply(
        async_client,
        ticket_id=context["ticket"]["id"],
        conversation_id=context["conversation"]["id"],
        content="We have reviewed your request and started the refund.",
    )

    response = await async_client.get("/tickets", params={"page_size": 100})

    assert response.status_code == 200
    item = next(
        entry
        for entry in response.json()["items"]
        if entry["id"] == context["ticket"]["id"]
    )
    assert item["needs_agent_response"] is False
    assert item["last_message_preview"] == "We have reviewed your request and started the refund."
    assert item["last_customer_message_at"] is not None
    assert item["last_message_at"] is not None


@pytest.mark.asyncio
async def test_ticket_list_ignores_staff_only_messages_for_customer_preview(async_client: AsyncClient):
    suffix = str(uuid4())
    subject = f"Staff-only preview {suffix}"
    context = await create_ticket_with_context(async_client, subject=subject)

    agent = await async_create_user(async_client, role="support_agent")
    assignment_response = await async_client.patch(
        f"/tickets/{context['ticket']['id']}",
        json={"assigned_to_id": agent["id"]},
    )
    assert assignment_response.status_code == 200

    staff_only_response = await async_client.post(
        "/messages",
        json={
            "conversation_id": context["conversation"]["id"],
            "sender_type": "system",
            "content": "Internal approval note for supervisors only.",
            "visibility": "staff_only",
            "model_generated": False,
            "message_metadata": {"source": "integration-test"},
        },
    )
    assert staff_only_response.status_code == 201

    response = await async_client.get("/tickets", params={"page_size": 100})

    assert response.status_code == 200
    item = next(
        entry
        for entry in response.json()["items"]
        if entry["id"] == context["ticket"]["id"]
    )
    assert item["last_message_preview"] == "Need help with an escalation-sensitive case."
    assert item["needs_agent_response"] is True
