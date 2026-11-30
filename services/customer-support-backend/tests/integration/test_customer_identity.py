from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.tenant import (
    Tenant,
    TenantMembership,
    TenantMembershipRole,
    TenantStatus,
)
from app.models.user import User, UserAuthProvider, UserIdentityKind, UserRole


PASSWORD = "StrongPassword123!"


def _submit_support_request(
    client: TestClient,
    *,
    email: str,
) -> dict[str, object]:
    response = client.post(
        "/support/requests",
        headers={"Idempotency-Key": f"identity-{uuid4()}"},
        json={
            "customer_email": email,
            "customer_name": "Portal Identity Customer",
            "subject": "Need help with my order",
            "category": "general",
            "message": "Please help me check this issue.",
            "channel": "web",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _exchange_claim(
    client: TestClient,
    *,
    token: str,
) -> str:
    response = client.post(
        "/customer/portal/claims/exchange",
        json={"token": token},
    )
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


async def _load_user_by_email(email: str) -> dict[str, object]:
    async with AsyncSessionLocal() as session:
        user = await session.scalar(select(User).where(User.email == email))
        assert user is not None
        return {
            "id": str(user.id),
            "email": user.email,
            "role": user.role,
            "identity_kind": user.identity_kind,
            "auth_provider": user.auth_provider,
            "password_login_enabled": user.password_login_enabled,
            "hashed_password": user.hashed_password,
            "firebase_uid": user.firebase_uid,
        }


async def _grant_staff_membership(*, user_id: str) -> str:
    async with AsyncSessionLocal() as session:
        tenant = Tenant(
            name=f"Customer Collision Tenant {uuid4()}",
            slug=f"customer-collision-{uuid4()}",
            status=TenantStatus.ACTIVE,
        )
        session.add(tenant)
        await session.flush()
        session.add(
            TenantMembership(
                tenant_id=tenant.id,
                user_id=UUID(user_id),
                role=TenantMembershipRole.ADMINISTRATOR,
                is_active=True,
            )
        )
        await session.commit()
        return str(tenant.id)


async def _link_firebase_identity(*, user_id: str) -> None:
    async with AsyncSessionLocal() as session:
        user = await session.get(User, UUID(user_id))
        assert user is not None
        user.firebase_uid = f"firebase-customer-{uuid4()}"
        await session.commit()


def test_support_intake_creates_portal_only_customer_identity(
    client: TestClient,
) -> None:
    email = f"portal-only-{uuid4()}@example.com"

    payload = _submit_support_request(client, email=email)
    user = client.portal.call(_load_user_by_email, email)

    assert user["role"] == UserRole.CUSTOMER
    assert user["identity_kind"] == UserIdentityKind.CUSTOMER
    assert user["auth_provider"] == UserAuthProvider.CUSTOMER_PORTAL
    assert user["password_login_enabled"] is False
    assert user["hashed_password"] is None
    assert user["firebase_uid"] is None

    login_response = client.post(
        "/auth/login",
        data={
            "username": email,
            "password": PASSWORD,
        },
    )
    assert login_response.status_code == 401

    customer_token = _exchange_claim(
        client,
        token=payload["portal_claim_token"],
    )
    customer_headers = {"Authorization": f"Bearer {customer_token}"}
    ticket_response = client.get(
        f"/customer/tickets/{payload['ticket_id']}",
        headers=customer_headers,
    )
    assert ticket_response.status_code == 200


def test_customer_portal_token_cannot_authorize_staff_or_workspace_routes(
    client: TestClient,
) -> None:
    email = f"portal-boundary-{uuid4()}@example.com"
    payload = _submit_support_request(client, email=email)
    customer_token = _exchange_claim(
        client,
        token=payload["portal_claim_token"],
    )
    headers = {"Authorization": f"Bearer {customer_token}"}

    memberships_response = client.get("/auth/tenant-memberships", headers=headers)
    assert memberships_response.status_code == 403
    assert "Customer portal tokens" in memberships_response.json()["detail"]

    tenant_context_response = client.get("/auth/tenant-context", headers=headers)
    assert tenant_context_response.status_code == 403
    assert "Customer portal tokens" in tenant_context_response.json()["detail"]

    workspace_response = client.post(
        "/workspaces",
        headers=headers,
        json={"name": f"Illicit Workspace {uuid4()}"},
    )
    assert workspace_response.status_code == 403

    employees_response = client.get("/employees", headers=headers)
    assert employees_response.status_code == 403


def test_customer_portal_token_remains_customer_scoped_after_staff_membership_collision(
    client: TestClient,
) -> None:
    email = f"portal-collision-{uuid4()}@example.com"
    payload = _submit_support_request(client, email=email)
    user = client.portal.call(_load_user_by_email, email)
    tenant_id = client.portal.call(_grant_staff_membership, user_id=user["id"])
    client.portal.call(_link_firebase_identity, user_id=user["id"])

    customer_token = _exchange_claim(
        client,
        token=payload["portal_claim_token"],
    )
    customer_headers = {
        "Authorization": f"Bearer {customer_token}",
        "X-Tenant-ID": tenant_id,
    }

    tenant_context_response = client.get(
        "/auth/tenant-context",
        headers=customer_headers,
    )
    assert tenant_context_response.status_code == 403
    assert "Customer portal tokens" in tenant_context_response.json()["detail"]

    ticket_response = client.get(
        f"/customer/tickets/{payload['ticket_id']}",
        headers=customer_headers,
    )
    assert ticket_response.status_code == 200
