from uuid import uuid4

from fastapi.testclient import TestClient

from app.core.database import AsyncSessionLocal
from app.models.tenant import TenantMembershipRole
from app.models.user import UserRole
from app.schemas.user import UserCreate
from app.services.tenant import TenantService
from app.services.tenant_membership import TenantMembershipService
from app.services.user import UserService


PASSWORD = "StrongPassword123!"


async def _create_user_direct(*, role: UserRole, name: str = "Tenant Agent User"):
    async with AsyncSessionLocal() as session:
        return await UserService(session).create_user(
            UserCreate(
                email=f"tenant-assignment-{role.value}-{uuid4()}@example.com",
                password=PASSWORD,
                full_name=name,
                role=role,
            )
        )


async def _create_tenant_direct(*, label: str):
    async with AsyncSessionLocal() as session:
        return await TenantService(session).create_tenant(
            name=f"Assignment Tenant {label}",
            slug=f"assignment-tenant-{label.lower()}-{uuid4()}",
        )


async def _create_membership_direct(*, tenant_id, user_id, role):
    async with AsyncSessionLocal() as session:
        return await TenantMembershipService(session).create_membership(
            tenant_id=tenant_id,
            user_id=user_id,
            role=role,
        )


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


def _setup_supervisor_for_two_tenants(client: TestClient):
    supervisor = client.portal.call(
        _create_user_direct,
        role=UserRole.SUPERVISOR,
        name="Tenant Assignment Supervisor",
    )
    administrator = client.portal.call(
        _create_user_direct,
        role=UserRole.ADMINISTRATOR,
        name="Tenant Assignment Administrator",
    )
    tenant_a = client.portal.call(_create_tenant_direct, label="A")
    tenant_b = client.portal.call(_create_tenant_direct, label="B")
    for tenant in (tenant_a, tenant_b):
        client.portal.call(
            _create_membership_direct,
            tenant_id=tenant.id,
            user_id=supervisor.id,
            role=TenantMembershipRole.SUPERVISOR,
        )
        client.portal.call(
            _create_membership_direct,
            tenant_id=tenant.id,
            user_id=administrator.id,
            role=TenantMembershipRole.ADMINISTRATOR,
        )
    return (
        supervisor,
        tenant_a,
        tenant_b,
        _login(client, email=supervisor.email),
        _login(client, email=administrator.email),
    )


def _create_customer(client: TestClient, *, token: str, tenant, user=None):
    user = user or client.portal.call(_create_user_direct, role=UserRole.CUSTOMER)
    response = client.post(
        "/customers",
        headers=_headers(token, tenant.id),
        json={
            "user_id": str(user.id),
            "external_customer_id": f"QA-{uuid4()}",
            "metadata_json": {},
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _create_ticket(client: TestClient, *, token: str, tenant):
    customer = _create_customer(client, token=token, tenant=tenant)
    response = client.post(
        "/tickets",
        headers=_headers(token, tenant.id),
        json={
            "customer_id": customer["id"],
            "subject": "Tenant assignment isolation",
            "category": "general",
            "priority": "normal",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _create_queue(client: TestClient, *, token: str, tenant, name="general_support"):
    response = client.post(
        "/assignments/queues",
        headers=_headers(token, tenant.id),
        json={
            "name": name,
            "display_name": name.replace("_", " ").title(),
            "description": "Tenant assignment isolation queue",
            "requires_supervisor": False,
            "max_active_assignments_per_agent": 5,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _create_agent_profile(
    client: TestClient,
    *,
    token: str,
    tenant,
    queue_id: str,
    name: str,
    capacity: int = 5,
):
    user = client.portal.call(
        _create_user_direct,
        role=UserRole.SUPPORT_AGENT,
        name=name,
    )
    client.portal.call(
        _create_membership_direct,
        tenant_id=tenant.id,
        user_id=user.id,
        role=TenantMembershipRole.SUPPORT_AGENT,
    )
    profile_response = client.post(
        "/assignments/agents",
        headers=_headers(token, tenant.id),
        json={
            "user_id": str(user.id),
            "availability_status": "available",
            "is_assignable": True,
            "max_active_assignments": capacity,
            "current_shift_started_at": "2026-07-23T18:17:46.000Z",
        },
    )
    assert profile_response.status_code == 201, profile_response.text
    profile = profile_response.json()

    membership_response = client.post(
        f"/assignments/agents/{profile['id']}/queues",
        headers=_headers(token, tenant.id),
        json={
            "queue_id": queue_id,
            "skill_level": "standard",
            "responsibility_type": "secondary",
            "is_active": True,
        },
    )
    assert membership_response.status_code == 201, membership_response.text
    return profile


def test_cross_tenant_queue_access_and_update_denied(client: TestClient):
    _, tenant_a, tenant_b, supervisor_token, _ = _setup_supervisor_for_two_tenants(
        client
    )
    queue_a = _create_queue(client, token=supervisor_token, tenant=tenant_a)
    queue_b = _create_queue(client, token=supervisor_token, tenant=tenant_b)

    list_a = client.get(
        "/assignments/queues",
        headers=_headers(supervisor_token, tenant_a.id),
    )
    assert list_a.status_code == 200
    assert [queue["id"] for queue in list_a.json()] == [queue_a["id"]]

    assert client.get(
        f"/assignments/queues/{queue_b['id']}",
        headers=_headers(supervisor_token, tenant_a.id),
    ).status_code == 404
    assert client.patch(
        f"/assignments/queues/{queue_b['id']}",
        headers=_headers(supervisor_token, tenant_a.id),
        json={"display_name": "Cross tenant update"},
    ).status_code == 404


def test_cross_tenant_queue_insertion_and_routing_denied(client: TestClient):
    (
        _,
        tenant_a,
        tenant_b,
        supervisor_token,
        administrator_token,
    ) = _setup_supervisor_for_two_tenants(client)
    ticket_a = _create_ticket(client, token=administrator_token, tenant=tenant_a)
    queue_b = _create_queue(client, token=supervisor_token, tenant=tenant_b)

    enqueue = client.post(
        f"/assignments/tickets/{ticket_a['id']}/enqueue",
        headers=_headers(supervisor_token, tenant_a.id),
        json={"queue_id": queue_b["id"]},
    )
    assert enqueue.status_code == 404

    assign_next = client.post(
        f"/assignments/queues/{queue_b['id']}/assign-next",
        headers=_headers(supervisor_token, tenant_a.id),
        json={},
    )
    assert assign_next.status_code == 404


def test_cross_tenant_assignment_and_candidate_filtering(client: TestClient):
    (
        _,
        tenant_a,
        tenant_b,
        supervisor_token,
        administrator_token,
    ) = _setup_supervisor_for_two_tenants(client)
    queue_a = _create_queue(client, token=supervisor_token, tenant=tenant_a)
    queue_b = _create_queue(client, token=supervisor_token, tenant=tenant_b)
    ticket_a = _create_ticket(client, token=administrator_token, tenant=tenant_a)
    profile_b = _create_agent_profile(
        client,
        token=supervisor_token,
        tenant=tenant_b,
        queue_id=queue_b["id"],
        name="Tenant B Agent",
    )

    manual = client.post(
        f"/assignments/tickets/{ticket_a['id']}/manual-assign",
        headers=_headers(supervisor_token, tenant_a.id),
        json={
            "queue_id": queue_b["id"],
            "agent_profile_id": profile_b["id"],
            "override_membership": True,
            "override_capacity": True,
        },
    )
    assert manual.status_code == 404

    preview = client.post(
        f"/assignments/tickets/{ticket_a['id']}/preview",
        headers=_headers(supervisor_token, tenant_a.id),
        json={"queue_id": queue_a["id"]},
    )
    assert preview.status_code == 200
    assert preview.json()["eligible_agents"] == []


def test_reassignment_cannot_cross_tenant(client: TestClient):
    (
        _,
        tenant_a,
        tenant_b,
        supervisor_token,
        administrator_token,
    ) = _setup_supervisor_for_two_tenants(client)
    queue_a = _create_queue(client, token=supervisor_token, tenant=tenant_a)
    queue_b = _create_queue(client, token=supervisor_token, tenant=tenant_b)
    ticket_a = _create_ticket(client, token=administrator_token, tenant=tenant_a)
    profile_a = _create_agent_profile(
        client,
        token=supervisor_token,
        tenant=tenant_a,
        queue_id=queue_a["id"],
        name="Tenant A Agent",
    )
    profile_b = _create_agent_profile(
        client,
        token=supervisor_token,
        tenant=tenant_b,
        queue_id=queue_b["id"],
        name="Tenant B Agent",
    )

    assign = client.post(
        f"/assignments/tickets/{ticket_a['id']}/manual-assign",
        headers=_headers(supervisor_token, tenant_a.id),
        json={
            "queue_id": queue_a["id"],
            "agent_profile_id": profile_a["id"],
        },
    )
    assert assign.status_code == 200, assign.text

    reassign = client.post(
        f"/assignments/tickets/{ticket_a['id']}/reassign",
        headers=_headers(supervisor_token, tenant_a.id),
        json={
            "queue_id": queue_b["id"],
            "agent_profile_id": profile_b["id"],
            "override_membership": True,
            "override_capacity": True,
        },
    )
    assert reassign.status_code == 404


def test_same_tenant_capacity_and_fairness_still_work(client: TestClient):
    (
        _,
        tenant_a,
        _,
        supervisor_token,
        administrator_token,
    ) = _setup_supervisor_for_two_tenants(client)
    queue = _create_queue(client, token=supervisor_token, tenant=tenant_a)
    busy_profile = _create_agent_profile(
        client,
        token=supervisor_token,
        tenant=tenant_a,
        queue_id=queue["id"],
        name="Busy Tenant A Agent",
    )
    idle_profile = _create_agent_profile(
        client,
        token=supervisor_token,
        tenant=tenant_a,
        queue_id=queue["id"],
        name="Idle Tenant A Agent",
    )
    warmup_ticket = _create_ticket(
        client,
        token=administrator_token,
        tenant=tenant_a,
    )
    target_ticket = _create_ticket(
        client,
        token=administrator_token,
        tenant=tenant_a,
    )

    warmup = client.post(
        f"/assignments/tickets/{warmup_ticket['id']}/manual-assign",
        headers=_headers(supervisor_token, tenant_a.id),
        json={
            "queue_id": queue["id"],
            "agent_profile_id": busy_profile["id"],
        },
    )
    assert warmup.status_code == 200, warmup.text

    auto_assign = client.post(
        f"/assignments/tickets/{target_ticket['id']}/auto-assign",
        headers=_headers(supervisor_token, tenant_a.id),
        json={"queue_id": queue["id"]},
    )
    assert auto_assign.status_code == 200, auto_assign.text
    assert auto_assign.json()["agent_profile_id"] == idle_profile["id"]
