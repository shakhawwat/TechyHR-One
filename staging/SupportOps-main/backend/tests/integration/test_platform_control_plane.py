from __future__ import annotations

from uuid import uuid4

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.platform_access import PlatformAccess, PlatformAccessRole
from app.models.tenant import TenantMembershipRole
from app.models.user import UserRole
from app.services.tenant import TenantService
from app.services.tenant_membership import TenantMembershipService
from app.services.user import UserService
from app.schemas.user import UserCreate
from tests.conftest import SyncASGIClient


PASSWORD = "StrongPassword123!"


async def _create_user_direct(*, role: UserRole):
    async with AsyncSessionLocal() as session:
        return await UserService(session).create_user(
            UserCreate(
                email=f"platform-{role.value}-{uuid4()}@example.com",
                password=PASSWORD,
                full_name=f"Platform {role.value}",
                role=role,
            )
        )


async def _create_tenant_direct(*, label: str):
    async with AsyncSessionLocal() as session:
        return await TenantService(session).create_tenant(
            name=f"Platform Tenant {label}",
            slug=f"platform-tenant-{label.lower()}-{uuid4()}",
        )


async def _create_membership_direct(
    *,
    tenant_id,
    user_id,
    role: TenantMembershipRole,
):
    async with AsyncSessionLocal() as session:
        return await TenantMembershipService(session).create_membership(
            tenant_id=tenant_id,
            user_id=user_id,
            role=role,
        )


async def _grant_platform_access_direct(
    *,
    user_id,
    active: bool = True,
):
    async with AsyncSessionLocal() as session:
        access = PlatformAccess(
            user_id=user_id,
            role=PlatformAccessRole.PLATFORM_ADMIN,
            is_active=active,
            granted_reason="test grant",
        )
        session.add(access)
        await session.commit()
        await session.refresh(access)
        return access


async def _deactivate_tenant_memberships_direct(*, user_id):
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(PlatformAccess).where(PlatformAccess.user_id == user_id)
        )
        assert result.scalar_one_or_none() is not None


def _login(client: SyncASGIClient, *, email: str) -> str:
    response = client.post(
        "/auth/login",
        data={
            "username": email,
            "password": PASSWORD,
        },
    )
    assert response.status_code == 200
    return response.json()["access_token"]


def _headers(token: str, tenant_id: str | None = None) -> dict[str, str]:
    headers = {"Authorization": f"Bearer {token}"}
    if tenant_id:
        headers["X-Tenant-ID"] = tenant_id
    return headers


def _setup_tenant_user(
    client: SyncASGIClient,
    *,
    user_role: UserRole,
    membership_role: TenantMembershipRole,
):
    user = client.portal.call(_create_user_direct, role=user_role)
    tenant = client.portal.call(_create_tenant_direct, label=membership_role.value)
    client.portal.call(
        _create_membership_direct,
        tenant_id=tenant.id,
        user_id=user.id,
        role=membership_role,
    )
    return user, tenant, _login(client, email=user.email)


def test_platform_apis_require_authentication(
    anonymous_client: SyncASGIClient,
) -> None:
    response = anonymous_client.get("/platform/overview")

    assert response.status_code == 401


def test_tenant_roles_do_not_grant_platform_access(
    client: SyncASGIClient,
) -> None:
    for user_role, membership_role in (
        (UserRole.ADMINISTRATOR, TenantMembershipRole.ADMINISTRATOR),
        (UserRole.SUPERVISOR, TenantMembershipRole.SUPERVISOR),
        (UserRole.SUPPORT_AGENT, TenantMembershipRole.SUPPORT_AGENT),
    ):
        _, tenant, token = _setup_tenant_user(
            client,
            user_role=user_role,
            membership_role=membership_role,
        )

        response = client.get(
            "/platform/overview",
            headers=_headers(token, str(tenant.id)),
        )

        assert response.status_code == 403


def test_inactive_platform_access_is_denied(
    client: SyncASGIClient,
) -> None:
    user, tenant, token = _setup_tenant_user(
        client,
        user_role=UserRole.ADMINISTRATOR,
        membership_role=TenantMembershipRole.ADMINISTRATOR,
    )
    client.portal.call(
        _grant_platform_access_direct,
        user_id=user.id,
        active=False,
    )

    response = client.get(
        "/platform/overview",
        headers=_headers(token, str(tenant.id)),
    )

    assert response.status_code == 403


def test_platform_admin_can_use_platform_apis_without_tenant_header(
    client: SyncASGIClient,
) -> None:
    user, _, token = _setup_tenant_user(
        client,
        user_role=UserRole.SUPPORT_AGENT,
        membership_role=TenantMembershipRole.SUPPORT_AGENT,
    )
    client.portal.call(_grant_platform_access_direct, user_id=user.id)

    access = client.get("/platform/access", headers=_headers(token))
    overview = client.get("/platform/overview", headers=_headers(token))

    assert access.status_code == 200
    assert access.json()["role"] == "platform_admin"
    assert overview.status_code == 200
    assert "ticket_count" in overview.json()


def test_forged_tenant_header_does_not_grant_platform_access(
    client: SyncASGIClient,
) -> None:
    _, tenant, token = _setup_tenant_user(
        client,
        user_role=UserRole.ADMINISTRATOR,
        membership_role=TenantMembershipRole.ADMINISTRATOR,
    )

    response = client.get(
        "/platform/tenants",
        headers=_headers(token, str(tenant.id)),
    )

    assert response.status_code == 403


def test_platform_admin_can_list_multiple_tenants_with_safe_metadata(
    client: SyncASGIClient,
) -> None:
    user, tenant_a, token = _setup_tenant_user(
        client,
        user_role=UserRole.ADMINISTRATOR,
        membership_role=TenantMembershipRole.ADMINISTRATOR,
    )
    tenant_b = client.portal.call(_create_tenant_direct, label="B")
    client.portal.call(_grant_platform_access_direct, user_id=user.id)

    response = client.get("/platform/tenants", headers=_headers(token))

    assert response.status_code == 200
    payload = response.json()
    tenant_ids = {item["id"] for item in payload["items"]}
    assert str(tenant_a.id) in tenant_ids
    assert str(tenant_b.id) in tenant_ids
    serialized = str(payload).lower()
    assert "draft_content" not in serialized
    assert "message body" not in serialized
    assert "storage_key" not in serialized


def test_platform_tenant_detail_is_aggregate_only(
    client: SyncASGIClient,
) -> None:
    user, tenant, token = _setup_tenant_user(
        client,
        user_role=UserRole.ADMINISTRATOR,
        membership_role=TenantMembershipRole.ADMINISTRATOR,
    )
    client.portal.call(_grant_platform_access_direct, user_id=user.id)

    response = client.get(
        f"/platform/tenants/{tenant.id}",
        headers=_headers(token),
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["id"] == str(tenant.id)
    assert "agent_run_count" in payload
    assert "approval_request_count" in payload
    assert "conversation" not in payload
    assert "attachments" not in payload
