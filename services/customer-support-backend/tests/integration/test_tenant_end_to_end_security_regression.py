import os
from uuid import uuid4
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.core.database import AsyncSessionLocal
from app.models.agent_run import AgentRun, AgentRunStatus
from app.models.approval_request import ApprovalRequest
from app.models.message_attachment import MessageAttachment
from app.models.notification import Notification
from app.models.notification_recipient import NotificationRecipient
from app.models.tenant import TenantMembershipRole
from app.models.user import UserRole
from app.schemas.user import UserCreate
from app.services.tenant import TenantService
from app.services.tenant_membership import TenantMembershipService
from app.services.user import UserService


PASSWORD = "StrongPassword123!"


async def _create_user_direct(*, role: UserRole, name: str):
    async with AsyncSessionLocal() as session:
        return await UserService(session).create_user(
            UserCreate(
                email=f"t8-{role.value}-{uuid4()}@example.com",
                password=PASSWORD,
                full_name=name,
                role=role,
            )
        )


async def _create_tenant_direct(*, label: str):
    async with AsyncSessionLocal() as session:
        return await TenantService(session).create_tenant(
            name=f"T8 Tenant {label}",
            slug=f"t8-tenant-{label.lower()}-{uuid4()}",
        )


async def _create_membership_direct(*, tenant_id, user_id, role):
    async with AsyncSessionLocal() as session:
        return await TenantMembershipService(session).create_membership(
            tenant_id=tenant_id,
            user_id=user_id,
            role=role,
        )


async def _create_agent_run_and_approval_direct(
    *,
    ticket_id,
    conversation_id,
    message_id,
    requested_by_id,
):
    async with AsyncSessionLocal() as session:
        run = AgentRun(
            ticket_id=ticket_id,
            conversation_id=conversation_id,
            triggering_message_id=message_id,
            status=AgentRunStatus.WAITING_FOR_APPROVAL,
            intent="refund_request",
            requires_approval=True,
            state_json={"requires_human_handoff": True},
        )
        session.add(run)
        await session.flush()
        approval = ApprovalRequest(
            agent_run_id=run.id,
            requested_by_id=requested_by_id,
            reason="T8 approval isolation",
            draft_content="Tenant-private draft content",
            approval_metadata={
                "action_type": "refund",
                "risk_level": "high",
                "tenant_private": True,
            },
        )
        session.add(approval)
        await session.commit()
        await session.refresh(run)
        await session.refresh(approval)
        return run, approval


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


async def _create_message_attachment_direct(*, message_id, storage_key: str):
    async with AsyncSessionLocal() as session:
        attachment = MessageAttachment(
            message_id=message_id,
            uploader_user_id=None,
            storage_key=storage_key,
            file_name="tenant-private.txt",
            content_type="text/plain",
            file_size_bytes=12,
        )
        session.add(attachment)
        await session.commit()
        await session.refresh(attachment)
        return attachment


def _login(client: TestClient, *, email: str) -> str:
    response = client.post(
        "/auth/login",
        data={"username": email, "password": PASSWORD},
    )
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def _headers(token: str, tenant_id) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "X-Tenant-ID": str(tenant_id),
    }


def _setup_two_tenants(client: TestClient):
    tenant_a = client.portal.call(_create_tenant_direct, label="A")
    tenant_b = client.portal.call(_create_tenant_direct, label="B")

    admin_a = client.portal.call(
        _create_user_direct, role=UserRole.ADMINISTRATOR, name="T8 Admin A"
    )
    admin_b = client.portal.call(
        _create_user_direct, role=UserRole.ADMINISTRATOR, name="T8 Admin B"
    )
    supervisor_a = client.portal.call(
        _create_user_direct, role=UserRole.SUPERVISOR, name="T8 Supervisor A"
    )
    supervisor_b = client.portal.call(
        _create_user_direct, role=UserRole.SUPERVISOR, name="T8 Supervisor B"
    )
    agent_a = client.portal.call(
        _create_user_direct, role=UserRole.SUPPORT_AGENT, name="T8 Agent A"
    )
    agent_b = client.portal.call(
        _create_user_direct, role=UserRole.SUPPORT_AGENT, name="T8 Agent B"
    )

    for tenant, admin, supervisor, agent in (
        (tenant_a, admin_a, supervisor_a, agent_a),
        (tenant_b, admin_b, supervisor_b, agent_b),
    ):
        for user, role in (
            (admin, TenantMembershipRole.ADMINISTRATOR),
            (supervisor, TenantMembershipRole.SUPERVISOR),
            (agent, TenantMembershipRole.SUPPORT_AGENT),
        ):
            client.portal.call(
                _create_membership_direct,
                tenant_id=tenant.id,
                user_id=user.id,
                role=role,
            )

    return {
        "tenant_a": tenant_a,
        "tenant_b": tenant_b,
        "admin_a": admin_a,
        "admin_b": admin_b,
        "supervisor_a": supervisor_a,
        "supervisor_b": supervisor_b,
        "agent_a": agent_a,
        "agent_b": agent_b,
        "admin_a_token": _login(client, email=admin_a.email),
        "admin_b_token": _login(client, email=admin_b.email),
        "supervisor_a_token": _login(client, email=supervisor_a.email),
        "supervisor_b_token": _login(client, email=supervisor_b.email),
    }


def _create_customer(client: TestClient, *, token: str, tenant):
    user = client.portal.call(
        _create_user_direct,
        role=UserRole.CUSTOMER,
        name=f"T8 Customer {tenant.slug}",
    )
    response = client.post(
        "/customers",
        headers=_headers(token, tenant.id),
        json={
            "user_id": str(user.id),
            "external_customer_id": f"T8-CUST-{uuid4()}",
            "metadata_json": {"tenant_slug": tenant.slug},
        },
    )
    assert response.status_code == 201, response.text
    return response.json(), user


def _create_order(client: TestClient, *, token: str, tenant, customer_id: str):
    response = client.post(
        "/orders",
        headers=_headers(token, tenant.id),
        json={
            "customer_id": customer_id,
            "order_number": f"T8-ORDER-{uuid4()}",
            "currency": "USD",
            "shipping_amount": "1.00",
            "tax_amount": "1.00",
            "items": [
                {
                    "product_name": "Tenant widget",
                    "sku": f"T8-SKU-{uuid4()}",
                    "quantity": 1,
                    "unit_price": "10.00",
                }
            ],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _create_ticket_bundle(client: TestClient, *, token: str, tenant):
    customer, user = _create_customer(client, token=token, tenant=tenant)
    order = _create_order(
        client, token=token, tenant=tenant, customer_id=customer["id"]
    )
    ticket_response = client.post(
        "/tickets",
        headers=_headers(token, tenant.id),
        json={
            "customer_id": customer["id"],
            "order_id": order["id"],
            "subject": f"T8 ticket {tenant.slug}",
            "description": "Tenant-private ticket",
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
            "content": f"T8 private message for {tenant.slug}",
        },
    )
    assert message_response.status_code == 201, message_response.text
    message = message_response.json()

    storage_key = f"tenants/{tenant.id}/t8/{uuid4()}.txt"
    attachment = client.portal.call(
        _create_message_attachment_direct,
        message_id=message["id"],
        storage_key=storage_key,
    )

    return {
        "customer": customer,
        "customer_user": user,
        "order": order,
        "ticket": ticket,
        "conversation": conversation,
        "message": message,
        "attachment": attachment,
        "storage_key": storage_key,
    }


def _create_queue(client: TestClient, *, token: str, tenant, name: str):
    response = client.post(
        "/assignments/queues",
        headers=_headers(token, tenant.id),
        json={
            "name": name,
            "display_name": name.replace("_", " ").title(),
            "description": "T8 queue",
            "requires_supervisor": False,
            "max_active_assignments_per_agent": 5,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _create_agent_profile(client: TestClient, *, token: str, tenant, user_id):
    response = client.post(
        "/assignments/agents",
        headers=_headers(token, tenant.id),
        json={
            "user_id": str(user_id),
            "availability_status": "available",
            "is_assignable": True,
            "max_active_assignments": 5,
            "current_shift_started_at": "2026-08-13T00:00:00.000Z",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _create_knowledge_document(client: TestClient, *, token: str, tenant):
    response = client.post(
        "/knowledge/documents",
        headers=_headers(token, tenant.id),
        json={
            "title": f"T8 Shared Policy {tenant.slug}",
            "slug": "t8-shared-policy",
            "document_type": "policy",
            "original_content": (
                f"Tenant-private policy content for {tenant.slug}. "
                "Escalate platinum refund exceptions."
            ),
            "tags": ["t8"],
            "document_metadata": {},
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _create_evaluation_dataset(client: TestClient, *, token: str, tenant):
    dataset_response = client.post(
        "/evaluations/datasets",
        headers=_headers(token, tenant.id),
        json={
            "name": f"T8 Evaluation {tenant.slug}",
            "description": "Tenant-private evaluation",
            "version": "1.0.0",
            "metadata_json": {"tenant_slug": tenant.slug},
        },
    )
    assert dataset_response.status_code == 201, dataset_response.text
    dataset = dataset_response.json()
    case_response = client.post(
        f"/evaluations/datasets/{dataset['id']}/cases",
        headers=_headers(token, tenant.id),
        json={
            "case_key": f"case-{uuid4()}",
            "title": "T8 evaluation case",
            "input_payload_json": {
                "intent": "refund_request",
                "queue": "general_support",
                "policy_result": {"tenant_slug": tenant.slug},
            },
            "expected_intent": "refund_request",
            "expected_queue": "general_support",
        },
    )
    assert case_response.status_code == 201, case_response.text
    execution_response = client.post(
        f"/evaluations/datasets/{dataset['id']}/execute",
        headers=_headers(token, tenant.id),
    )
    assert execution_response.status_code == 201, execution_response.text
    return dataset, execution_response.json()


def _create_simulation(client: TestClient, *, token: str, tenant):
    response = client.post(
        "/simulations",
        headers=_headers(token, tenant.id),
        json={"name": f"T8 Simulation {tenant.slug}", "seed": 2026},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _assert_not_found_or_forbidden(response):
    assert response.status_code in {403, 404}, response.text


def test_t8_core_resources_lifecycle_storage_realtime_and_memory_are_isolated(
    client: TestClient,
) -> None:
    ctx = _setup_two_tenants(client)
    tenant_a = ctx["tenant_a"]
    tenant_b = ctx["tenant_b"]
    admin_a_headers = _headers(ctx["admin_a_token"], tenant_a.id)
    admin_b_headers = _headers(ctx["admin_b_token"], tenant_b.id)
    bundle_a = _create_ticket_bundle(
        client, token=ctx["admin_a_token"], tenant=tenant_a
    )
    bundle_b = _create_ticket_bundle(
        client, token=ctx["admin_b_token"], tenant=tenant_b
    )

    for path in (
        f"/customers/{bundle_b['customer']['id']}",
        f"/orders/{bundle_b['order']['id']}",
        f"/orders/by-number/{bundle_b['order']['order_number']}",
        f"/orders/customer/{bundle_b['customer']['id']}",
        f"/tickets/{bundle_b['ticket']['id']}",
        f"/tickets/by-number/{bundle_b['ticket']['ticket_number']}",
        f"/tickets/customer/{bundle_b['customer']['id']}",
        f"/conversations/{bundle_b['conversation']['id']}",
        f"/conversations/ticket/{bundle_b['ticket']['id']}",
        f"/messages/{bundle_b['message']['id']}",
        f"/messages/conversation/{bundle_b['conversation']['id']}",
        f"/memory/tickets/{bundle_b['ticket']['id']}/context",
        f"/memory/customers/{bundle_b['customer']['id']}/unresolved",
        f"/tickets/{bundle_b['ticket']['id']}/attachments",
        f"/storage/download/{bundle_b['storage_key']}",
    ):
        _assert_not_found_or_forbidden(client.get(path, headers=admin_a_headers))

    assert client.get(
        f"/tickets/{bundle_a['ticket']['id']}",
        headers=admin_a_headers,
    ).status_code == 200
    _assert_not_found_or_forbidden(
        client.patch(
            f"/tickets/{bundle_b['ticket']['id']}",
            headers=admin_a_headers,
            json={"priority": "urgent"},
        )
    )
    _assert_not_found_or_forbidden(
        client.post(
            "/tickets",
            headers=admin_a_headers,
            json={
                "customer_id": bundle_a["customer"]["id"],
                "order_id": bundle_b["order"]["id"],
                "subject": "Cross tenant order spoof",
                "category": "general",
                "priority": "normal",
            },
        )
    )
    _assert_not_found_or_forbidden(
        client.post(
            "/messages",
            headers=admin_a_headers,
            json={
                "conversation_id": bundle_b["conversation"]["id"],
                "sender_type": "system",
                "visibility": "staff_only",
                "content": "cross tenant message",
            },
        )
    )
    _assert_not_found_or_forbidden(
        client.post(
            f"/staff/tickets/{bundle_b['ticket']['id']}/presence",
            headers=admin_a_headers,
            json={"presence": "online"},
        )
    )
    assert client.get(
        f"/storage/download/{bundle_b['storage_key']}",
        headers=admin_b_headers,
    ).status_code == 404


def test_t8_queue_assignment_agent_and_ai_approval_surfaces_are_isolated(
    client: TestClient,
) -> None:
    ctx = _setup_two_tenants(client)
    tenant_a = ctx["tenant_a"]
    tenant_b = ctx["tenant_b"]
    admin_a_headers = _headers(ctx["admin_a_token"], tenant_a.id)
    bundle_a = _create_ticket_bundle(
        client, token=ctx["admin_a_token"], tenant=tenant_a
    )
    bundle_b = _create_ticket_bundle(
        client, token=ctx["admin_b_token"], tenant=tenant_b
    )
    queue_a = _create_queue(
        client, token=ctx["supervisor_a_token"], tenant=tenant_a, name="general_support"
    )
    queue_b = _create_queue(
        client, token=ctx["supervisor_b_token"], tenant=tenant_b, name="general_support"
    )
    _create_agent_profile(
        client, token=ctx["supervisor_a_token"], tenant=tenant_a, user_id=ctx["agent_a"].id
    )
    profile_b = _create_agent_profile(
        client, token=ctx["supervisor_b_token"], tenant=tenant_b, user_id=ctx["agent_b"].id
    )
    run_b, approval_b = client.portal.call(
        _create_agent_run_and_approval_direct,
        ticket_id=bundle_b["ticket"]["id"],
        conversation_id=bundle_b["conversation"]["id"],
        message_id=bundle_b["message"]["id"],
        requested_by_id=ctx["supervisor_b"].id,
    )

    assert client.get(
        "/assignments/queues",
        headers=admin_a_headers,
    ).json()[0]["id"] == queue_a["id"]
    _assert_not_found_or_forbidden(
        client.get(f"/assignments/queues/{queue_b['id']}", headers=admin_a_headers)
    )
    _assert_not_found_or_forbidden(
        client.get(f"/assignments/agents/{profile_b['id']}", headers=admin_a_headers)
    )
    _assert_not_found_or_forbidden(
        client.post(
            f"/assignments/tickets/{bundle_a['ticket']['id']}/enqueue",
            headers=admin_a_headers,
            json={"queue_id": queue_b["id"]},
        )
    )
    _assert_not_found_or_forbidden(
        client.post(
            f"/assignments/tickets/{bundle_a['ticket']['id']}/assign",
            headers=admin_a_headers,
            json={
                "queue_id": queue_a["id"],
                "agent_profile_id": profile_b["id"],
                "reason": "cross tenant agent",
            },
        )
    )
    _assert_not_found_or_forbidden(
        client.post(
            f"/ai/tickets/{bundle_b['ticket']['id']}/process",
            headers=admin_a_headers,
            json={
                "conversation_id": bundle_b["conversation"]["id"],
                "triggering_message_id": bundle_b["message"]["id"],
                "force": True,
            },
        )
    )
    _assert_not_found_or_forbidden(
        client.get(f"/ai/runs/{run_b.id}", headers=admin_a_headers)
    )
    _assert_not_found_or_forbidden(
        client.get(f"/ai/approvals/{approval_b.id}", headers=admin_a_headers)
    )
    _assert_not_found_or_forbidden(
        client.post(
            f"/ai/approvals/{approval_b.id}/approve",
            headers=admin_a_headers,
            json={"reviewer_notes": "cross tenant approval"},
        )
    )
    agent_runs_a = client.get("/agent-runs", headers=admin_a_headers)
    assert agent_runs_a.status_code == 200
    assert str(run_b.id) not in str(agent_runs_a.json())
    approvals_a = client.get("/approvals", headers=admin_a_headers)
    assert approvals_a.status_code == 200
    assert str(approval_b.id) not in str(approvals_a.json())


def test_t8_knowledge_notifications_analytics_evaluations_and_simulations_are_isolated(
    client: TestClient,
) -> None:
    ctx = _setup_two_tenants(client)
    tenant_a = ctx["tenant_a"]
    tenant_b = ctx["tenant_b"]
    admin_a_headers = _headers(ctx["admin_a_token"], tenant_a.id)
    _create_ticket_bundle(
        client, token=ctx["admin_a_token"], tenant=tenant_a
    )
    bundle_b = _create_ticket_bundle(
        client, token=ctx["admin_b_token"], tenant=tenant_b
    )
    doc_a = _create_knowledge_document(client, token=ctx["admin_a_token"], tenant=tenant_a)
    doc_b = _create_knowledge_document(client, token=ctx["admin_b_token"], tenant=tenant_b)
    recipient_b = client.portal.call(
        _create_notification_direct,
        user_id=ctx["admin_b"].id,
        ticket_id=bundle_b["ticket"]["id"],
        title="T8 Tenant B notification",
    )
    dataset_b, execution_b = _create_evaluation_dataset(
        client, token=ctx["supervisor_b_token"], tenant=tenant_b
    )

    assert doc_a["slug"] == doc_b["slug"]
    docs_a = client.get("/knowledge/documents", headers=admin_a_headers)
    assert docs_a.status_code == 200
    doc_ids = [doc["id"] for doc in docs_a.json()]
    assert doc_a["id"] in doc_ids
    assert doc_b["id"] not in doc_ids
    _assert_not_found_or_forbidden(
        client.get(f"/knowledge/documents/{doc_b['id']}", headers=admin_a_headers)
    )
    _assert_not_found_or_forbidden(
        client.patch(
            f"/knowledge/documents/{doc_b['id']}",
            headers=admin_a_headers,
            json={"title": "Cross tenant update"},
        )
    )
    search_a = client.get(
        "/knowledge/search",
        headers=admin_a_headers,
        params={"q": "platinum refund", "limit": 10},
    )
    assert search_a.status_code == 200
    assert doc_b["id"] not in str(search_a.json())

    inbox_a = client.get("/notifications", headers=admin_a_headers)
    assert inbox_a.status_code == 200
    assert str(recipient_b.id) not in str(inbox_a.json())
    _assert_not_found_or_forbidden(
        client.get(f"/notifications/{recipient_b.id}", headers=admin_a_headers)
    )
    analytics_a = client.get("/analytics/overview", headers=admin_a_headers)
    assert analytics_a.status_code == 200
    assert analytics_a.json()["total_tickets"] == 1

    _assert_not_found_or_forbidden(
        client.get(f"/evaluations/datasets/{dataset_b['id']}", headers=admin_a_headers)
    )
    _assert_not_found_or_forbidden(
        client.get(
            f"/evaluations/executions/{execution_b['id']}",
            headers=admin_a_headers,
        )
    )
    _assert_not_found_or_forbidden(
        client.get(
            f"/evaluations/executions/{execution_b['id']}/results",
            headers=admin_a_headers,
        )
    )
    executions_a = client.get("/evaluations/executions", headers=admin_a_headers)
    assert executions_a.status_code == 200
    assert execution_b["id"] not in str(executions_a.json())

    with patch.dict(os.environ, {"SIMULATION_MODE": "true"}):
        simulation_a = _create_simulation(
            client, token=ctx["admin_a_token"], tenant=tenant_a
        )
        simulation_b = _create_simulation(
            client, token=ctx["admin_b_token"], tenant=tenant_b
        )
        simulations_a = client.get("/simulations", headers=admin_a_headers)
        assert simulations_a.status_code == 200
        assert simulation_a["id"] in str(simulations_a.json())
        assert simulation_b["id"] not in str(simulations_a.json())
        _assert_not_found_or_forbidden(
            client.get(f"/simulations/{simulation_b['id']}", headers=admin_a_headers)
        )
        _assert_not_found_or_forbidden(
            client.get(
                f"/simulations/{simulation_b['id']}/report",
                headers=admin_a_headers,
            )
        )
