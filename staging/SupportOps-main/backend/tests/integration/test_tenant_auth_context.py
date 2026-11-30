from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.tenant import (
    LEGACY_TENANT_ID,
    LEGACY_TENANT_SLUG,
    TenantMembership,
    TenantMembershipRole,
    TenantStatus,
)
from app.models.user import UserRole
from app.schemas.user import UserCreate
from app.services.tenant import TenantService
from app.services.tenant_membership import TenantMembershipService
from app.services.user import UserService


PASSWORD = "StrongPassword123!"


async def _create_user_direct(
    *,
    email: str,
    role: UserRole,
):
    async with AsyncSessionLocal() as session:
        return await UserService(session).create_user(
            UserCreate(
                email=email,
                password=PASSWORD,
                full_name="Tenant Context User",
                role=role,
            )
        )


async def _create_tenant_direct(
    *,
    name: str,
    slug: str,
):
    async with AsyncSessionLocal() as session:
        return await TenantService(session).create_tenant(
            name=name,
            slug=slug,
        )


async def _create_membership_direct(
    *,
    tenant_id,
    user_id,
    role: TenantMembershipRole,
    is_active: bool = True,
):
    async with AsyncSessionLocal() as session:
        return await TenantMembershipService(session).create_membership(
            tenant_id=tenant_id,
            user_id=user_id,
            role=role,
            is_active=is_active,
        )


async def _set_tenant_status_direct(
    *,
    tenant_id,
    status: TenantStatus,
) -> None:
    async with AsyncSessionLocal() as session:
        tenant = await TenantService(session).get_tenant(tenant_id)
        tenant.status = status
        await session.commit()


async def _set_all_memberships_inactive_direct(
    *,
    user_id,
) -> None:
    async with AsyncSessionLocal() as session:
        memberships = (
            (
                await session.execute(
                    select(TenantMembership).where(
                        TenantMembership.user_id == user_id,
                    )
                )
            )
            .scalars()
            .all()
        )
        for membership in memberships:
            membership.is_active = False
        await session.commit()


def _create_user(
    client: TestClient,
    *,
    role: str = "customer",
) -> dict[str, object]:
    response = client.post(
        "/users",
        json={
            "email": f"tenant-context-{role}-{uuid4()}@example.com",
            "password": PASSWORD,
            "full_name": "Tenant Context User",
            "role": role,
        },
    )
    assert response.status_code == 201
    return response.json()


def _login(
    client: TestClient,
    *,
    email: str,
) -> str:
    response = client.post(
        "/auth/login",
        data={
            "username": email,
            "password": PASSWORD,
        },
    )
    assert response.status_code == 200
    return response.json()["access_token"]


def _auth_headers(token: str, **extra: str) -> dict[str, str]:
    headers = {"Authorization": f"Bearer {token}"}
    headers.update(extra)
    return headers


def test_legacy_user_resolves_legacy_tenant_context(client: TestClient) -> None:
    user = _create_user(client, role="support_agent")
    token = _login(client, email=str(user["email"]))

    response = client.get(
        "/auth/tenant-context",
        headers=_auth_headers(token),
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["user_id"] == user["id"]
    assert payload["tenant_id"] == str(LEGACY_TENANT_ID)
    assert payload["tenant_slug"] == LEGACY_TENANT_SLUG
    assert payload["role"] == "support_agent"


def test_tenant_handoff_lists_single_membership_as_default(
    client: TestClient,
) -> None:
    user = _create_user(client, role="supervisor")
    token = _login(client, email=str(user["email"]))

    response = client.get(
        "/auth/tenant-memberships",
        headers=_auth_headers(token),
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["membership_count"] == 1
    assert payload["requires_selection"] is False
    assert payload["no_workspace"] is False
    assert payload["default_tenant_id"] == str(LEGACY_TENANT_ID)
    assert payload["memberships"][0]["tenant_slug"] == LEGACY_TENANT_SLUG
    assert payload["memberships"][0]["role"] == "supervisor"


def test_tenant_handoff_zero_memberships_returns_no_workspace(
    client: TestClient,
) -> None:
    user = client.portal.call(
        _create_user_direct,
        email=f"zero-membership-{uuid4()}@example.com",
        role=UserRole.SUPPORT_AGENT,
    )
    client.portal.call(_set_all_memberships_inactive_direct, user_id=user.id)
    token = _login(client, email=user.email)

    handoff_response = client.get(
        "/auth/tenant-memberships",
        headers=_auth_headers(token),
    )
    context_response = client.get(
        "/auth/tenant-context",
        headers=_auth_headers(token),
    )

    assert handoff_response.status_code == 200
    payload = handoff_response.json()
    assert payload["membership_count"] == 0
    assert payload["requires_selection"] is False
    assert payload["no_workspace"] is True
    assert payload["default_tenant_id"] is None
    assert payload["memberships"] == []
    assert context_response.status_code == 403
    assert context_response.json()["detail"] == (
        "Authenticated user has no active tenant memberships."
    )


def test_tenant_handoff_multiple_memberships_requires_explicit_selection(
    client: TestClient,
) -> None:
    user = client.portal.call(
        _create_user_direct,
        email=f"multi-membership-{uuid4()}@example.com",
        role=UserRole.SUPPORT_AGENT,
    )
    tenant = client.portal.call(
        _create_tenant_direct,
        name="Explicit Selection Tenant",
        slug=f"explicit-selection-{uuid4()}",
    )
    client.portal.call(
        _create_membership_direct,
        tenant_id=tenant.id,
        user_id=user.id,
        role=TenantMembershipRole.ADMINISTRATOR,
    )
    token = _login(client, email=user.email)

    handoff_response = client.get(
        "/auth/tenant-memberships",
        headers=_auth_headers(token),
    )
    ambiguous_context_response = client.get(
        "/auth/tenant-context",
        headers=_auth_headers(token),
    )
    selected_context_response = client.get(
        "/auth/tenant-context",
        headers=_auth_headers(token, **{"X-Tenant-ID": str(tenant.id)}),
    )

    assert handoff_response.status_code == 200
    payload = handoff_response.json()
    assert payload["membership_count"] == 2
    assert payload["requires_selection"] is True
    assert payload["no_workspace"] is False
    assert payload["default_tenant_id"] is None
    assert {membership["tenant_id"] for membership in payload["memberships"]} == {
        str(LEGACY_TENANT_ID),
        str(tenant.id),
    }
    assert ambiguous_context_response.status_code == 409
    assert ambiguous_context_response.json()["detail"] == (
        "Active tenant selection required. Send X-Tenant-ID or "
        "X-Tenant-Slug for tenant-scoped operations."
    )
    assert selected_context_response.status_code == 200
    assert selected_context_response.json()["tenant_id"] == str(tenant.id)
    assert selected_context_response.json()["role"] == "administrator"


def test_tenant_handoff_excludes_inactive_membership_and_tenant(
    client: TestClient,
) -> None:
    user = client.portal.call(
        _create_user_direct,
        email=f"handoff-inactive-{uuid4()}@example.com",
        role=UserRole.SUPERVISOR,
    )
    inactive_membership_tenant = client.portal.call(
        _create_tenant_direct,
        name="Inactive Membership Handoff Tenant",
        slug=f"inactive-membership-handoff-{uuid4()}",
    )
    inactive_tenant = client.portal.call(
        _create_tenant_direct,
        name="Inactive Handoff Tenant",
        slug=f"inactive-handoff-tenant-{uuid4()}",
    )
    client.portal.call(
        _create_membership_direct,
        tenant_id=inactive_membership_tenant.id,
        user_id=user.id,
        role=TenantMembershipRole.SUPERVISOR,
        is_active=False,
    )
    client.portal.call(
        _create_membership_direct,
        tenant_id=inactive_tenant.id,
        user_id=user.id,
        role=TenantMembershipRole.ADMINISTRATOR,
    )
    client.portal.call(
        _set_tenant_status_direct,
        tenant_id=inactive_tenant.id,
        status=TenantStatus.INACTIVE,
    )
    token = _login(client, email=user.email)

    response = client.get(
        "/auth/tenant-memberships",
        headers=_auth_headers(token),
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["membership_count"] == 1
    assert payload["default_tenant_id"] == str(LEGACY_TENANT_ID)
    assert {membership["tenant_id"] for membership in payload["memberships"]} == {
        str(LEGACY_TENANT_ID),
    }


def test_user_with_membership_resolves_requested_tenant(
    client: TestClient,
) -> None:
    user = client.portal.call(
        _create_user_direct,
        email=f"tenant-a-user-{uuid4()}@example.com",
        role=UserRole.CUSTOMER,
    )
    tenant = client.portal.call(
        _create_tenant_direct,
        name="Tenant A",
        slug=f"tenant-a-{uuid4()}",
    )
    client.portal.call(
        _create_membership_direct,
        tenant_id=tenant.id,
        user_id=user.id,
        role=TenantMembershipRole.SUPPORT_AGENT,
    )
    token = _login(client, email=user.email)

    response = client.get(
        "/auth/tenant-context",
        headers=_auth_headers(token, **{"X-Tenant-ID": str(tenant.id)}),
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["tenant_id"] == str(tenant.id)
    assert payload["tenant_slug"] == tenant.slug
    assert payload["role"] == "support_agent"


def test_tenant_header_validation_rejects_conflicting_selectors(
    client: TestClient,
) -> None:
    user = _create_user(client, role="administrator")
    token = _login(client, email=str(user["email"]))

    response = client.get(
        "/auth/tenant-context",
        headers=_auth_headers(
            token,
            **{
                "X-Tenant-ID": str(LEGACY_TENANT_ID),
                "X-Tenant-Slug": LEGACY_TENANT_SLUG,
            },
        ),
    )

    assert response.status_code == 403
    assert response.json()["detail"] == (
        "Specify either X-Tenant-ID or X-Tenant-Slug, not both."
    )


def test_same_user_can_have_different_roles_in_two_tenants(
    client: TestClient,
) -> None:
    user = client.portal.call(
        _create_user_direct,
        email=f"multi-role-user-{uuid4()}@example.com",
        role=UserRole.SUPPORT_AGENT,
    )
    tenant_a = client.portal.call(
        _create_tenant_direct,
        name="Role Tenant A",
        slug=f"role-tenant-a-{uuid4()}",
    )
    tenant_b = client.portal.call(
        _create_tenant_direct,
        name="Role Tenant B",
        slug=f"role-tenant-b-{uuid4()}",
    )
    client.portal.call(
        _create_membership_direct,
        tenant_id=tenant_a.id,
        user_id=user.id,
        role=TenantMembershipRole.SUPPORT_AGENT,
    )
    client.portal.call(
        _create_membership_direct,
        tenant_id=tenant_b.id,
        user_id=user.id,
        role=TenantMembershipRole.SUPERVISOR,
    )
    token = _login(client, email=user.email)

    response_a = client.get(
        "/auth/tenant-context",
        headers=_auth_headers(token, **{"X-Tenant-Slug": tenant_a.slug}),
    )
    response_b = client.get(
        "/auth/tenant-context",
        headers=_auth_headers(token, **{"X-Tenant-Slug": tenant_b.slug}),
    )

    assert response_a.status_code == 200
    assert response_b.status_code == 200
    assert response_a.json()["role"] == "support_agent"
    assert response_b.json()["role"] == "supervisor"


def test_membership_role_is_authoritative(client: TestClient) -> None:
    user = client.portal.call(
        _create_user_direct,
        email=f"global-admin-member-customer-{uuid4()}@example.com",
        role=UserRole.ADMINISTRATOR,
    )
    tenant = client.portal.call(
        _create_tenant_direct,
        name="Membership Authority Tenant",
        slug=f"membership-authority-{uuid4()}",
    )
    client.portal.call(
        _create_membership_direct,
        tenant_id=tenant.id,
        user_id=user.id,
        role=TenantMembershipRole.CUSTOMER,
    )
    token = _login(client, email=user.email)

    response = client.get(
        "/auth/tenant-context",
        headers=_auth_headers(token, **{"X-Tenant-ID": str(tenant.id)}),
    )

    assert response.status_code == 200
    assert response.json()["role"] == "customer"


def test_non_member_cannot_access_requested_tenant(client: TestClient) -> None:
    user = _create_user(client, role="administrator")
    tenant = client.portal.call(
        _create_tenant_direct,
        name="No Membership Tenant",
        slug=f"no-membership-{uuid4()}",
    )
    token = _login(client, email=str(user["email"]))

    response = client.get(
        "/auth/tenant-context",
        headers=_auth_headers(token, **{"X-Tenant-ID": str(tenant.id)}),
    )

    assert response.status_code == 403
    assert response.json()["detail"] == (
        "Authenticated user is not a member of this tenant."
    )


def test_inactive_membership_denied(client: TestClient) -> None:
    user = client.portal.call(
        _create_user_direct,
        email=f"inactive-member-{uuid4()}@example.com",
        role=UserRole.SUPPORT_AGENT,
    )
    tenant = client.portal.call(
        _create_tenant_direct,
        name="Inactive Membership Tenant",
        slug=f"inactive-membership-{uuid4()}",
    )
    client.portal.call(
        _create_membership_direct,
        tenant_id=tenant.id,
        user_id=user.id,
        role=TenantMembershipRole.SUPPORT_AGENT,
        is_active=False,
    )
    token = _login(client, email=user.email)

    response = client.get(
        "/auth/tenant-context",
        headers=_auth_headers(token, **{"X-Tenant-ID": str(tenant.id)}),
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "Tenant membership is inactive."


def test_inactive_tenant_denied(client: TestClient) -> None:
    user = client.portal.call(
        _create_user_direct,
        email=f"inactive-tenant-user-{uuid4()}@example.com",
        role=UserRole.SUPERVISOR,
    )
    tenant = client.portal.call(
        _create_tenant_direct,
        name="Inactive Tenant",
        slug=f"inactive-tenant-{uuid4()}",
    )
    client.portal.call(
        _create_membership_direct,
        tenant_id=tenant.id,
        user_id=user.id,
        role=TenantMembershipRole.SUPERVISOR,
    )
    client.portal.call(
        _set_tenant_status_direct,
        tenant_id=tenant.id,
        status=TenantStatus.INACTIVE,
    )
    token = _login(client, email=user.email)

    response = client.get(
        "/auth/tenant-context",
        headers=_auth_headers(token, **{"X-Tenant-ID": str(tenant.id)}),
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "Tenant is inactive."


def test_tenant_admin_is_not_admin_of_another_tenant(
    client: TestClient,
) -> None:
    user = client.portal.call(
        _create_user_direct,
        email=f"tenant-admin-limited-{uuid4()}@example.com",
        role=UserRole.ADMINISTRATOR,
    )
    tenant_a = client.portal.call(
        _create_tenant_direct,
        name="Admin Tenant A",
        slug=f"admin-tenant-a-{uuid4()}",
    )
    tenant_b = client.portal.call(
        _create_tenant_direct,
        name="Admin Tenant B",
        slug=f"admin-tenant-b-{uuid4()}",
    )
    client.portal.call(
        _create_membership_direct,
        tenant_id=tenant_a.id,
        user_id=user.id,
        role=TenantMembershipRole.ADMINISTRATOR,
    )
    token = _login(client, email=user.email)

    response_a = client.get(
        "/auth/tenant-context",
        headers=_auth_headers(token, **{"X-Tenant-ID": str(tenant_a.id)}),
    )
    response_b = client.get(
        "/auth/tenant-context",
        headers=_auth_headers(token, **{"X-Tenant-ID": str(tenant_b.id)}),
    )

    assert response_a.status_code == 200
    assert response_a.json()["role"] == "administrator"
    assert response_b.status_code == 403


def test_existing_legacy_authentication_remains_functional(
    client: TestClient,
) -> None:
    user = _create_user(client, role="administrator")
    token = _login(client, email=str(user["email"]))

    me_response = client.get(
        "/auth/me",
        headers=_auth_headers(token),
    )
    permissions_response = client.get(
        "/auth/permissions",
        headers=_auth_headers(token),
    )

    assert me_response.status_code == 200
    assert me_response.json()["user"]["role"] == "administrator"
    assert permissions_response.status_code == 200
    assert permissions_response.json()["role"] == "administrator"


def test_direct_user_provisioning_is_quarantined_to_legacy_workspace(
    client: TestClient,
) -> None:
    actor = _create_user(client, role="administrator")
    tenant = client.portal.call(
        _create_tenant_direct,
        name="Provisioning Quarantine Tenant",
        slug=f"provisioning-quarantine-{uuid4()}",
    )
    client.portal.call(
        _create_membership_direct,
        tenant_id=tenant.id,
        user_id=actor["id"],
        role=TenantMembershipRole.ADMINISTRATOR,
    )
    token = _login(client, email=str(actor["email"]))

    response = client.post(
        "/users",
        headers=_auth_headers(
            token,
            **{"X-Tenant-ID": str(tenant.id)},
        ),
        json={
            "email": f"blocked-direct-user-{uuid4()}@example.com",
            "password": PASSWORD,
            "full_name": "Blocked Direct User",
            "role": "support_agent",
        },
    )

    assert response.status_code == 403
    assert "staff invitations" in response.json()["detail"]


def test_permissions_use_selected_tenant_membership_role(
    client: TestClient,
) -> None:
    actor = _create_user(client, role="administrator")
    tenant = client.portal.call(
        _create_tenant_direct,
        name="Tenant Role Authority",
        slug=f"tenant-role-authority-{uuid4()}",
    )
    client.portal.call(
        _create_membership_direct,
        tenant_id=tenant.id,
        user_id=actor["id"],
        role=TenantMembershipRole.SUPPORT_AGENT,
    )
    token = _login(client, email=str(actor["email"]))

    response = client.get(
        "/auth/permissions",
        headers=_auth_headers(
            token,
            **{"X-Tenant-ID": str(tenant.id)},
        ),
    )

    assert response.status_code == 200
    assert response.json()["role"] == "support_agent"
    assert "system:admin" not in response.json()["permissions"]
