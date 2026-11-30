from uuid import uuid4

from fastapi.testclient import TestClient

from app.core.database import AsyncSessionLocal
from app.models.customer import Customer
from app.models.tenant import TenantMembershipRole
from app.models.user import UserRole
from app.schemas.user import UserCreate
from app.services.tenant import TenantService
from app.services.tenant_membership import TenantMembershipService
from app.services.user import UserService


PASSWORD = "StrongPassword123!"


async def _create_user_direct(*, role: UserRole):
    async with AsyncSessionLocal() as session:
        return await UserService(session).create_user(
            UserCreate(
                email=f"tenant-isolation-{role.value}-{uuid4()}@example.com",
                password=PASSWORD,
                full_name="Tenant Isolation User",
                role=role,
            )
        )


async def _create_tenant_direct(*, label: str):
    async with AsyncSessionLocal() as session:
        return await TenantService(session).create_tenant(
            name=f"Tenant {label}",
            slug=f"tenant-{label.lower()}-{uuid4()}",
        )


async def _create_membership_direct(*, tenant_id, user_id, role):
    async with AsyncSessionLocal() as session:
        return await TenantMembershipService(session).create_membership(
            tenant_id=tenant_id,
            user_id=user_id,
            role=role,
        )


async def _get_customer_tenant_id(customer_id):
    async with AsyncSessionLocal() as session:
        customer = await session.get(Customer, customer_id)
        assert customer is not None
        return customer.tenant_id


def _login(client: TestClient, *, email: str) -> str:
    response = client.post(
        "/auth/login",
        data={
            "username": email,
            "password": PASSWORD,
        },
    )
    assert response.status_code == 200
    return response.json()["access_token"]


def _headers(token: str, tenant_id) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "X-Tenant-ID": str(tenant_id),
    }


def _customer_payload(user_id, **extra):
    payload = {
        "user_id": str(user_id),
        "external_customer_id": f"EXT-{uuid4()}",
        "metadata_json": {},
    }
    payload.update(extra)
    return payload


def _order_payload(customer_id, **extra):
    payload = {
        "customer_id": str(customer_id),
        "order_number": f"SO-{uuid4()}",
        "currency": "USD",
        "shipping_amount": "1.00",
        "tax_amount": "1.00",
        "items": [
            {
                "product_name": "Tenant widget",
                "sku": f"SKU-{uuid4()}",
                "quantity": 1,
                "unit_price": "10.00",
            }
        ],
    }
    payload.update(extra)
    return payload


def _ticket_payload(customer_id, **extra):
    payload = {
        "customer_id": str(customer_id),
        "subject": "Tenant scoped ticket",
        "category": "general",
        "priority": "normal",
    }
    payload.update(extra)
    return payload


def _setup_admin_for_two_tenants(client: TestClient):
    admin = client.portal.call(_create_user_direct, role=UserRole.ADMINISTRATOR)
    tenant_a = client.portal.call(_create_tenant_direct, label="A")
    tenant_b = client.portal.call(_create_tenant_direct, label="B")
    for tenant in (tenant_a, tenant_b):
        client.portal.call(
            _create_membership_direct,
            tenant_id=tenant.id,
            user_id=admin.id,
            role=TenantMembershipRole.ADMINISTRATOR,
        )
    return admin, tenant_a, tenant_b, _login(client, email=admin.email)


def _create_customer_in_tenant(client, *, token, tenant, user=None):
    user = user or client.portal.call(_create_user_direct, role=UserRole.CUSTOMER)
    response = client.post(
        "/customers",
        headers=_headers(token, tenant.id),
        json=_customer_payload(user.id),
    )
    assert response.status_code == 201
    return response.json(), user


def _create_order_in_tenant(client, *, token, tenant, customer_id):
    response = client.post(
        "/orders",
        headers=_headers(token, tenant.id),
        json=_order_payload(customer_id),
    )
    assert response.status_code == 201
    return response.json()


def _create_ticket_in_tenant(client, *, token, tenant, customer_id, **extra):
    response = client.post(
        "/tickets",
        headers=_headers(token, tenant.id),
        json=_ticket_payload(customer_id, **extra),
    )
    assert response.status_code == 201
    return response.json()


def test_customer_create_read_list_update_is_tenant_scoped(client: TestClient):
    _, tenant_a, tenant_b, token = _setup_admin_for_two_tenants(client)
    customer_a, _ = _create_customer_in_tenant(
        client, token=token, tenant=tenant_a
    )
    customer_b, _ = _create_customer_in_tenant(
        client, token=token, tenant=tenant_b
    )

    assert client.get(
        f"/customers/{customer_a['id']}",
        headers=_headers(token, tenant_a.id),
    ).status_code == 200
    assert client.get(
        f"/customers/{customer_b['id']}",
        headers=_headers(token, tenant_a.id),
    ).status_code == 404
    assert client.patch(
        f"/customers/{customer_b['id']}",
        headers=_headers(token, tenant_a.id),
        json={"phone": "+15555550123"},
    ).status_code == 404


def test_order_create_read_list_update_is_tenant_scoped(client: TestClient):
    _, tenant_a, tenant_b, token = _setup_admin_for_two_tenants(client)
    customer_a, _ = _create_customer_in_tenant(
        client, token=token, tenant=tenant_a
    )
    customer_b, _ = _create_customer_in_tenant(
        client, token=token, tenant=tenant_b
    )
    order_a = _create_order_in_tenant(
        client, token=token, tenant=tenant_a, customer_id=customer_a["id"]
    )
    order_b = _create_order_in_tenant(
        client, token=token, tenant=tenant_b, customer_id=customer_b["id"]
    )

    assert client.get(
        f"/orders/{order_a['id']}",
        headers=_headers(token, tenant_a.id),
    ).status_code == 200
    assert client.get(
        f"/orders/{order_b['id']}",
        headers=_headers(token, tenant_a.id),
    ).status_code == 404
    assert client.get(
        f"/orders/customer/{customer_a['id']}",
        headers=_headers(token, tenant_a.id),
    ).status_code == 200
    assert client.get(
        f"/orders/customer/{customer_b['id']}",
        headers=_headers(token, tenant_a.id),
    ).status_code == 404
    assert client.patch(
        f"/orders/{order_b['id']}",
        headers=_headers(token, tenant_a.id),
        json={"status": "confirmed"},
    ).status_code == 404


def test_ticket_create_read_list_update_is_tenant_scoped(client: TestClient):
    _, tenant_a, tenant_b, token = _setup_admin_for_two_tenants(client)
    customer_a, _ = _create_customer_in_tenant(
        client, token=token, tenant=tenant_a
    )
    customer_b, _ = _create_customer_in_tenant(
        client, token=token, tenant=tenant_b
    )
    ticket_a = _create_ticket_in_tenant(
        client, token=token, tenant=tenant_a, customer_id=customer_a["id"]
    )
    ticket_b = _create_ticket_in_tenant(
        client, token=token, tenant=tenant_b, customer_id=customer_b["id"]
    )

    assert client.get(
        f"/tickets/{ticket_a['id']}",
        headers=_headers(token, tenant_a.id),
    ).status_code == 200
    assert client.get(
        f"/tickets/{ticket_b['id']}",
        headers=_headers(token, tenant_a.id),
    ).status_code == 404
    assert client.get(
        f"/tickets/customer/{customer_a['id']}",
        headers=_headers(token, tenant_a.id),
    ).status_code == 200
    assert client.get(
        f"/tickets/customer/{customer_b['id']}",
        headers=_headers(token, tenant_a.id),
    ).status_code == 404
    assert client.patch(
        f"/tickets/{ticket_b['id']}",
        headers=_headers(token, tenant_a.id),
        json={"subject": "Cross tenant edit"},
    ).status_code == 404


def test_cross_tenant_relationships_are_rejected(client: TestClient):
    _, tenant_a, tenant_b, token = _setup_admin_for_two_tenants(client)
    customer_a, _ = _create_customer_in_tenant(
        client, token=token, tenant=tenant_a
    )
    customer_b, _ = _create_customer_in_tenant(
        client, token=token, tenant=tenant_b
    )
    order_b = _create_order_in_tenant(
        client, token=token, tenant=tenant_b, customer_id=customer_b["id"]
    )

    assert client.post(
        "/orders",
        headers=_headers(token, tenant_a.id),
        json=_order_payload(customer_b["id"]),
    ).status_code == 404
    assert client.post(
        "/tickets",
        headers=_headers(token, tenant_a.id),
        json=_ticket_payload(customer_a["id"], order_id=order_b["id"]),
    ).status_code == 404


def test_customer_tenant_id_spoof_is_ignored(client: TestClient):
    _, tenant_a, tenant_b, token = _setup_admin_for_two_tenants(client)
    user = client.portal.call(_create_user_direct, role=UserRole.CUSTOMER)

    response = client.post(
        "/customers",
        headers=_headers(token, tenant_a.id),
        json=_customer_payload(user.id, tenant_id=str(tenant_b.id)),
    )

    assert response.status_code == 201
    customer_id = response.json()["id"]
    tenant_id = client.portal.call(_get_customer_tenant_id, customer_id)
    assert tenant_id == tenant_a.id
