from uuid import uuid4

from fastapi.testclient import TestClient

from app.core.database import AsyncSessionLocal
from app.models.agent_run import AgentRun, AgentRunStatus
from app.models.notification import Notification
from app.models.notification_recipient import NotificationRecipient
from app.models.tenant import TenantMembershipRole
from app.models.user import UserRole
from app.schemas.user import UserCreate
from app.services.tenant import TenantService
from app.services.tenant_membership import TenantMembershipService
from app.services.user import UserService


PASSWORD = "StrongPassword123!"


async def _create_user_direct(*, role: UserRole, name: str = "T7 User"):
    async with AsyncSessionLocal() as session:
        return await UserService(session).create_user(
            UserCreate(
                email=f"tenant-t7-{role.value}-{uuid4()}@example.com",
                password=PASSWORD,
                full_name=name,
                role=role,
            )
        )


async def _create_tenant_direct(*, label: str):
    async with AsyncSessionLocal() as session:
        return await TenantService(session).create_tenant(
            name=f"T7 Tenant {label}",
            slug=f"t7-tenant-{label.lower()}-{uuid4()}",
        )


async def _create_membership_direct(*, tenant_id, user_id, role):
    async with AsyncSessionLocal() as session:
        return await TenantMembershipService(session).create_membership(
            tenant_id=tenant_id,
            user_id=user_id,
            role=role,
        )


async def _create_agent_run_direct(*, ticket_id, conversation_id, message_id):
    async with AsyncSessionLocal() as session:
        run = AgentRun(
            ticket_id=ticket_id,
            conversation_id=conversation_id,
            triggering_message_id=message_id,
            status=AgentRunStatus.COMPLETED,
            state_json={},
        )
        session.add(run)
        await session.commit()
        await session.refresh(run)
        return run


async def _create_notification_direct(*, user_id, ticket_id, title: str):
    async with AsyncSessionLocal() as session:
        notification = Notification(
            notification_type="ticket_assigned",
            category="assignment",
            priority="normal",
            title=title,
            message=title,
            ticket_id=ticket_id,
            metadata_json={},
        )
        session.add(notification)
        await session.flush()
        recipient = NotificationRecipient(
            notification_id=notification.id,
            user_id=user_id,
            recipient_type="direct",
            delivery_status="delivered",
        )
        session.add(recipient)
        await session.commit()
        await session.refresh(recipient)
        return recipient


def _login(client: TestClient, *, email: str) -> str:
    response = client.post(
        "/auth/login",
        data={"username": email, "password": PASSWORD},
    )
    assert response.status_code == 200
    return response.json()["access_token"]


def _headers(token: str, tenant_id) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "X-Tenant-ID": str(tenant_id),
    }


def _setup_t7_admin_for_two_tenants(client: TestClient):
    administrator = client.portal.call(
        _create_user_direct,
        role=UserRole.ADMINISTRATOR,
        name="T7 Administrator",
    )
    tenant_a = client.portal.call(_create_tenant_direct, label="A")
    tenant_b = client.portal.call(_create_tenant_direct, label="B")
    for tenant in (tenant_a, tenant_b):
        client.portal.call(
            _create_membership_direct,
            tenant_id=tenant.id,
            user_id=administrator.id,
            role=TenantMembershipRole.ADMINISTRATOR,
        )
    return administrator, tenant_a, tenant_b, _login(client, email=administrator.email)


def _create_customer(client: TestClient, *, token: str, tenant):
    user = client.portal.call(_create_user_direct, role=UserRole.CUSTOMER)
    response = client.post(
        "/customers",
        headers=_headers(token, tenant.id),
        json={
            "user_id": str(user.id),
            "external_customer_id": f"T7-CUST-{uuid4()}",
            "metadata_json": {},
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _create_ticket_bundle(client: TestClient, *, token: str, tenant):
    customer = _create_customer(client, token=token, tenant=tenant)
    ticket_response = client.post(
        "/tickets",
        headers=_headers(token, tenant.id),
        json={
            "customer_id": customer["id"],
            "subject": "T7 tenant scoped ticket",
            "category": "general",
            "priority": "normal",
        },
    )
    assert ticket_response.status_code == 201, ticket_response.text
    ticket = ticket_response.json()
    conversation_response = client.post(
        "/conversations",
        headers=_headers(token, tenant.id),
        json={"ticket_id": ticket["id"], "channel": "web_chat"},
    )
    assert conversation_response.status_code == 201, conversation_response.text
    conversation = conversation_response.json()
    message_response = client.post(
        "/messages",
        headers=_headers(token, tenant.id),
        json={
            "conversation_id": conversation["id"],
            "sender_type": "system",
            "visibility": "staff_only",
            "content": "T7 seed message",
        },
    )
    assert message_response.status_code == 201, message_response.text
    return customer, ticket, conversation, message_response.json()


def test_conversations_and_messages_are_tenant_scoped(client: TestClient):
    _, tenant_a, tenant_b, token = _setup_t7_admin_for_two_tenants(client)
    _, ticket_a, conversation_a, message_a = _create_ticket_bundle(
        client, token=token, tenant=tenant_a
    )
    _, _, conversation_b, _ = _create_ticket_bundle(
        client, token=token, tenant=tenant_b
    )

    assert client.get(
        f"/conversations/{conversation_a['id']}",
        headers=_headers(token, tenant_a.id),
    ).status_code == 200
    assert client.get(
        f"/conversations/{conversation_b['id']}",
        headers=_headers(token, tenant_a.id),
    ).status_code == 404

    cross_message = client.post(
        "/messages",
        headers=_headers(token, tenant_a.id),
        json={
            "conversation_id": conversation_b["id"],
            "sender_type": "system",
            "visibility": "staff_only",
            "content": "cross tenant write",
        },
    )
    assert cross_message.status_code == 404
    assert client.get(
        f"/messages/{message_a['id']}",
        headers=_headers(token, tenant_a.id),
    ).status_code == 200
    assert client.get(
        f"/conversations/ticket/{ticket_a['id']}",
        headers=_headers(token, tenant_a.id),
    ).status_code == 200


def test_realtime_presence_cannot_cross_tenant(client: TestClient):
    _, tenant_a, tenant_b, token = _setup_t7_admin_for_two_tenants(client)
    _, _, _, _ = _create_ticket_bundle(client, token=token, tenant=tenant_a)
    _, ticket_b, _, _ = _create_ticket_bundle(client, token=token, tenant=tenant_b)

    response = client.post(
        f"/staff/tickets/{ticket_b['id']}/presence",
        headers=_headers(token, tenant_a.id),
        json={"presence": "online"},
    )
    assert response.status_code == 404


def test_notification_inbox_is_tenant_scoped(client: TestClient):
    admin, tenant_a, tenant_b, token = _setup_t7_admin_for_two_tenants(client)
    _, ticket_a, _, _ = _create_ticket_bundle(client, token=token, tenant=tenant_a)
    _, ticket_b, _, _ = _create_ticket_bundle(client, token=token, tenant=tenant_b)
    recipient_a = client.portal.call(
        _create_notification_direct,
        user_id=admin.id,
        ticket_id=ticket_a["id"],
        title="Tenant A notification",
    )
    recipient_b = client.portal.call(
        _create_notification_direct,
        user_id=admin.id,
        ticket_id=ticket_b["id"],
        title="Tenant B notification",
    )

    inbox_a = client.get("/notifications", headers=_headers(token, tenant_a.id))
    assert inbox_a.status_code == 200
    ids = [item["id"] for item in inbox_a.json()["items"]]
    assert str(recipient_a.id) in ids
    assert str(recipient_b.id) not in ids
    assert client.get(
        f"/notifications/{recipient_b.id}",
        headers=_headers(token, tenant_a.id),
    ).status_code == 404


def test_analytics_filters_before_aggregation(client: TestClient):
    _, tenant_a, tenant_b, token = _setup_t7_admin_for_two_tenants(client)
    _create_ticket_bundle(client, token=token, tenant=tenant_a)
    _create_ticket_bundle(client, token=token, tenant=tenant_b)

    overview_a = client.get("/analytics/overview", headers=_headers(token, tenant_a.id))
    assert overview_a.status_code == 200, overview_a.text
    assert overview_a.json()["total_tickets"] == 1

    ticket_metrics_a = client.get(
        "/analytics/tickets",
        headers=_headers(token, tenant_a.id),
    )
    assert ticket_metrics_a.status_code == 200, ticket_metrics_a.text
    assert ticket_metrics_a.json()["by_status"] == {"open": 1}


def test_evaluation_agent_run_access_is_tenant_scoped(client: TestClient):
    _, tenant_a, tenant_b, token = _setup_t7_admin_for_two_tenants(client)
    _, _, _, _ = _create_ticket_bundle(client, token=token, tenant=tenant_a)
    _, ticket_b, conversation_b, message_b = _create_ticket_bundle(
        client, token=token, tenant=tenant_b
    )
    run_b = client.portal.call(
        _create_agent_run_direct,
        ticket_id=ticket_b["id"],
        conversation_id=conversation_b["id"],
        message_id=message_b["id"],
    )

    response = client.get(
        f"/evaluations/agent-runs/{run_b.id}/history",
        headers=_headers(token, tenant_a.id),
    )
    assert response.status_code == 404


def test_memory_ticket_and_customer_access_is_tenant_scoped(client: TestClient):
    _, tenant_a, tenant_b, token = _setup_t7_admin_for_two_tenants(client)
    customer_a, ticket_a, _, _ = _create_ticket_bundle(
        client, token=token, tenant=tenant_a
    )
    customer_b, ticket_b, _, _ = _create_ticket_bundle(
        client, token=token, tenant=tenant_b
    )

    assert client.get(
        f"/memory/tickets/{ticket_a['id']}/context",
        headers=_headers(token, tenant_a.id),
    ).status_code == 200
    assert client.get(
        f"/memory/tickets/{ticket_b['id']}/context",
        headers=_headers(token, tenant_a.id),
    ).status_code == 404
    assert client.get(
        f"/memory/customers/{customer_b['id']}/unresolved",
        headers=_headers(token, tenant_a.id),
    ).status_code == 404
    assert client.get(
        f"/memory/customers/{customer_a['id']}/unresolved",
        headers=_headers(token, tenant_a.id),
    ).status_code == 200
