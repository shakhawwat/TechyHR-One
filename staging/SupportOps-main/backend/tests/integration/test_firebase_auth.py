from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.core.database import AsyncSessionLocal
from app.models.tenant import (
    TenantMembership,
    TenantMembershipRole,
)
from app.models.user import User, UserAuthProvider, UserIdentityKind, UserRole
from app.repositories.user import UserRepository
from app.schemas.user import UserCreate
from app.services.firebase_identity import (
    FirebaseTokenError,
    VerifiedFirebaseToken,
    firebase_token_verifier,
)
from app.services.tenant import TenantService
from app.services.tenant_membership import TenantMembershipService
from app.services.user import UserService


PASSWORD = "StrongPassword123!"


async def _create_user_direct(
    *,
    email: str,
    role: UserRole = UserRole.SUPPORT_AGENT,
) -> User:
    async with AsyncSessionLocal() as session:
        return await UserService(session).create_user(
            UserCreate(
                email=email,
                password=PASSWORD,
                full_name="Firebase Auth User",
                role=role,
            )
        )


async def _create_global_user_only_direct(
    *,
    email: str,
    role: UserRole = UserRole.CUSTOMER,
) -> User:
    async with AsyncSessionLocal() as session:
        user = await UserRepository(session).create(
            email=email,
            hashed_password=None,
            full_name="Firebase Auth User",
            role=role,
            identity_kind=(
                UserIdentityKind.CUSTOMER
                if role == UserRole.CUSTOMER
                else UserIdentityKind.STAFF
            ),
            auth_provider=UserAuthProvider.CUSTOMER_PORTAL,
            password_login_enabled=False,
        )
        await session.commit()
        return user


async def _set_firebase_uid_direct(
    *,
    user_id,
    firebase_uid: str | None,
) -> None:
    async with AsyncSessionLocal() as session:
        user = await session.get(User, user_id)
        assert user is not None
        user.firebase_uid = firebase_uid
        await session.commit()


async def _get_firebase_uid_direct(
    *,
    user_id,
) -> str | None:
    async with AsyncSessionLocal() as session:
        user = await session.get(User, user_id)
        assert user is not None
        return user.firebase_uid


async def _get_user_by_email_direct(
    *,
    email: str,
) -> dict[str, object] | None:
    async with AsyncSessionLocal() as session:
        user = (
            await session.execute(
                select(User).where(User.email == email.lower())
            )
        ).scalar_one_or_none()
        if user is None:
            return None
        memberships = (
            await session.execute(
                select(TenantMembership).where(
                    TenantMembership.user_id == user.id,
                )
            )
        ).scalars().all()
        return {
            "id": str(user.id),
            "email": user.email,
            "role": user.role,
            "identity_kind": user.identity_kind,
            "auth_provider": user.auth_provider,
            "password_login_enabled": user.password_login_enabled,
            "firebase_uid": user.firebase_uid,
            "membership_count": len(memberships),
        }


async def _count_users_by_email_direct(
    *,
    email: str,
) -> int:
    async with AsyncSessionLocal() as session:
        return int(
            (
                await session.execute(
                    select(func.count(User.id)).where(
                        User.email == email.lower(),
                    )
                )
            ).scalar_one()
        )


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
):
    async with AsyncSessionLocal() as session:
        return await TenantMembershipService(session).create_membership(
            tenant_id=tenant_id,
            user_id=user_id,
            role=role,
        )


async def _duplicate_firebase_uid_raises_direct() -> bool:
    firebase_uid = f"firebase-duplicate-{uuid4()}"
    async with AsyncSessionLocal() as session:
        first = await UserService(session).create_user(
            UserCreate(
                email=f"firebase-unique-a-{uuid4()}@example.com",
                password=PASSWORD,
                full_name="Firebase Unique A",
                role=UserRole.SUPPORT_AGENT,
            )
        )
        second = await UserService(session).create_user(
            UserCreate(
                email=f"firebase-unique-b-{uuid4()}@example.com",
                password=PASSWORD,
                full_name="Firebase Unique B",
                role=UserRole.SUPPORT_AGENT,
            )
        )
        first = await session.get(User, first.id)
        second = await session.get(User, second.id)
        assert first is not None
        assert second is not None
        first.firebase_uid = firebase_uid
        await session.commit()
        second.firebase_uid = firebase_uid
        try:
            await session.commit()
        except IntegrityError:
            await session.rollback()
            return True
        return False


def _firebase_headers(token: str = "firebase-token") -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
    }


def _mock_verified(
    monkeypatch: pytest.MonkeyPatch,
    *,
    uid: str,
    email: str | None = None,
    email_verified: bool = False,
) -> None:
    monkeypatch.setattr(
        firebase_token_verifier,
        "verify",
        lambda token: VerifiedFirebaseToken(
            uid=uid,
            email=email,
            email_verified=email_verified,
        ),
    )


def test_firebase_token_authenticates_existing_linked_user(
    anonymous_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    firebase_uid = f"firebase-linked-{uuid4()}"
    user = anonymous_client.portal.call(
        _create_user_direct,
        email=f"firebase-linked-{uuid4()}@example.com",
        role=UserRole.SUPPORT_AGENT,
    )
    anonymous_client.portal.call(
        _set_firebase_uid_direct,
        user_id=user.id,
        firebase_uid=firebase_uid,
    )
    _mock_verified(monkeypatch, uid=firebase_uid)

    response = anonymous_client.get(
        "/auth/me",
        headers=_firebase_headers(),
    )

    assert response.status_code == 200
    payload = response.json()["user"]
    assert payload["id"] == str(user.id)
    assert payload["role"] == "support_agent"
    assert "firebase_uid" not in payload


def test_invalid_firebase_token_returns_401(
    anonymous_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        firebase_token_verifier,
        "verify",
        lambda token: (_ for _ in ()).throw(
            FirebaseTokenError("Firebase authentication token is invalid.")
        ),
    )

    response = anonymous_client.get(
        "/auth/me",
        headers=_firebase_headers("not-a-legacy-or-firebase-token"),
    )

    assert response.status_code == 401


def test_expired_or_revoked_firebase_token_returns_401(
    anonymous_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        firebase_token_verifier,
        "verify",
        lambda token: (_ for _ in ()).throw(
            FirebaseTokenError("Firebase authentication token is invalid.")
        ),
    )

    response = anonymous_client.get(
        "/auth/me",
        headers=_firebase_headers("expired-or-revoked-firebase-token"),
    )

    assert response.status_code == 401


def test_unlinked_firebase_uid_without_safe_email_is_denied(
    anonymous_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _mock_verified(monkeypatch, uid=f"firebase-unlinked-{uuid4()}")

    response = anonymous_client.get(
        "/auth/me",
        headers=_firebase_headers(),
    )

    assert response.status_code == 401


def test_verified_email_links_existing_user_once(
    anonymous_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    email = f"firebase-link-email-{uuid4()}@example.com"
    firebase_uid = f"firebase-email-link-{uuid4()}"
    user = anonymous_client.portal.call(
        _create_user_direct,
        email=email,
        role=UserRole.SUPERVISOR,
    )
    _mock_verified(
        monkeypatch,
        uid=firebase_uid,
        email=email.upper(),
        email_verified=True,
    )

    response = anonymous_client.get(
        "/auth/me",
        headers=_firebase_headers(),
    )

    assert response.status_code == 200
    assert response.json()["user"]["id"] == str(user.id)
    assert anonymous_client.portal.call(
        _get_firebase_uid_direct,
        user_id=user.id,
    ) == firebase_uid


def test_verified_firebase_owner_bootstrap_creates_zero_workspace_staff_identity(
    anonymous_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    email = f"firebase-owner-bootstrap-{uuid4()}@example.com"
    firebase_uid = f"firebase-owner-bootstrap-{uuid4()}"
    _mock_verified(
        monkeypatch,
        uid=firebase_uid,
        email=email.upper(),
        email_verified=True,
    )

    response = anonymous_client.post(
        "/auth/firebase/bootstrap",
        headers=_firebase_headers(),
        json={"full_name": "Workspace Owner"},
    )

    assert response.status_code == 201, response.text
    payload = response.json()["user"]
    assert payload["email"] == email
    assert payload["role"] == UserRole.CUSTOMER
    stored = anonymous_client.portal.call(
        _get_user_by_email_direct,
        email=email,
    )
    assert stored == {
        "id": payload["id"],
        "email": email,
        "role": UserRole.CUSTOMER,
        "identity_kind": UserIdentityKind.STAFF,
        "auth_provider": UserAuthProvider.FIREBASE,
        "password_login_enabled": False,
        "firebase_uid": firebase_uid,
        "membership_count": 0,
    }

    handoff = anonymous_client.get(
        "/auth/tenant-memberships",
        headers=_firebase_headers(),
    )
    assert handoff.status_code == 200
    assert handoff.json()["no_workspace"] is True


def test_unverified_firebase_owner_bootstrap_is_rejected(
    anonymous_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    email = f"firebase-owner-unverified-{uuid4()}@example.com"
    _mock_verified(
        monkeypatch,
        uid=f"firebase-owner-unverified-{uuid4()}",
        email=email,
        email_verified=False,
    )

    response = anonymous_client.post(
        "/auth/firebase/bootstrap",
        headers=_firebase_headers(),
        json={"full_name": "Workspace Owner"},
    )

    assert response.status_code == 401
    assert anonymous_client.portal.call(
        _get_user_by_email_direct,
        email=email,
    ) is None


def test_verified_firebase_owner_bootstrap_links_existing_user_without_duplicate(
    anonymous_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    email = f"firebase-owner-existing-{uuid4()}@example.com"
    firebase_uid = f"firebase-owner-existing-{uuid4()}"
    user = anonymous_client.portal.call(
        _create_global_user_only_direct,
        email=email,
        role=UserRole.CUSTOMER,
    )
    before = anonymous_client.portal.call(
        _get_user_by_email_direct,
        email=email,
    )
    assert before is not None
    assert before["id"] == str(user.id)
    assert before["membership_count"] == 0
    _mock_verified(
        monkeypatch,
        uid=firebase_uid,
        email=email,
        email_verified=True,
    )

    response = anonymous_client.post(
        "/auth/firebase/bootstrap",
        headers=_firebase_headers(),
        json={"full_name": "Ignored Name"},
    )

    assert response.status_code == 201, response.text
    assert response.json()["user"]["id"] == str(user.id)
    stored = anonymous_client.portal.call(
        _get_user_by_email_direct,
        email=email,
    )
    assert stored is not None
    assert stored["id"] == str(user.id)
    assert stored["firebase_uid"] == firebase_uid
    assert stored["auth_provider"] == UserAuthProvider.FIREBASE
    assert stored["password_login_enabled"] is False
    assert stored["membership_count"] == 0
    assert anonymous_client.portal.call(
        _count_users_by_email_direct,
        email=email,
    ) == 1


def test_unverified_email_does_not_link_existing_user(
    anonymous_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    email = f"firebase-unverified-{uuid4()}@example.com"
    user = anonymous_client.portal.call(
        _create_user_direct,
        email=email,
        role=UserRole.SUPPORT_AGENT,
    )
    _mock_verified(
        monkeypatch,
        uid=f"firebase-unverified-{uuid4()}",
        email=email,
        email_verified=False,
    )

    response = anonymous_client.get(
        "/auth/me",
        headers=_firebase_headers(),
    )

    assert response.status_code == 401
    assert anonymous_client.portal.call(
        _get_firebase_uid_direct,
        user_id=user.id,
    ) is None


def test_firebase_uid_has_database_uniqueness_protection(
    anonymous_client: TestClient,
) -> None:
    assert anonymous_client.portal.call(
        _duplicate_firebase_uid_raises_direct,
    ) is True


def test_firebase_identity_does_not_supply_tenant_role(
    anonymous_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    firebase_uid = f"firebase-role-{uuid4()}"
    user = anonymous_client.portal.call(
        _create_user_direct,
        email=f"firebase-role-{uuid4()}@example.com",
        role=UserRole.SUPPORT_AGENT,
    )
    anonymous_client.portal.call(
        _set_firebase_uid_direct,
        user_id=user.id,
        firebase_uid=firebase_uid,
    )
    _mock_verified(monkeypatch, uid=firebase_uid)

    response = anonymous_client.get(
        "/auth/tenant-context",
        headers=_firebase_headers(),
    )

    assert response.status_code == 200
    assert response.json()["role"] == "support_agent"


def test_firebase_authenticated_user_still_requires_tenant_membership(
    anonymous_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    firebase_uid = f"firebase-no-membership-{uuid4()}"
    user = anonymous_client.portal.call(
        _create_user_direct,
        email=f"firebase-no-membership-{uuid4()}@example.com",
        role=UserRole.SUPPORT_AGENT,
    )
    anonymous_client.portal.call(
        _set_firebase_uid_direct,
        user_id=user.id,
        firebase_uid=firebase_uid,
    )
    anonymous_client.portal.call(
        _set_all_memberships_inactive_direct,
        user_id=user.id,
    )
    _mock_verified(monkeypatch, uid=firebase_uid)

    response = anonymous_client.get(
        "/auth/tenant-context",
        headers=_firebase_headers(),
    )

    assert response.status_code == 403
    assert response.json()["detail"] == (
        "Authenticated user has no active tenant memberships."
    )


def test_firebase_cross_tenant_selection_remains_denied(
    anonymous_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    firebase_uid = f"firebase-cross-tenant-{uuid4()}"
    user = anonymous_client.portal.call(
        _create_user_direct,
        email=f"firebase-cross-tenant-{uuid4()}@example.com",
        role=UserRole.SUPPORT_AGENT,
    )
    tenant = anonymous_client.portal.call(
        _create_tenant_direct,
        name="Firebase Other Tenant",
        slug=f"firebase-other-{uuid4()}",
    )
    anonymous_client.portal.call(
        _set_firebase_uid_direct,
        user_id=user.id,
        firebase_uid=firebase_uid,
    )
    _mock_verified(monkeypatch, uid=firebase_uid)

    response = anonymous_client.get(
        "/auth/tenant-context",
        headers={
            **_firebase_headers(),
            "X-Tenant-ID": str(tenant.id),
        },
    )

    assert response.status_code == 403


def test_legacy_login_still_works_after_firebase_support(
    anonymous_client: TestClient,
) -> None:
    email = f"firebase-legacy-{uuid4()}@example.com"
    user = anonymous_client.portal.call(
        _create_user_direct,
        email=email,
        role=UserRole.SUPPORT_AGENT,
    )

    login_response = anonymous_client.post(
        "/auth/login",
        data={
            "username": email,
            "password": PASSWORD,
        },
    )
    assert login_response.status_code == 200

    me_response = anonymous_client.get(
        "/auth/me",
        headers=_firebase_headers(login_response.json()["access_token"]),
    )

    assert me_response.status_code == 200
    assert me_response.json()["user"]["id"] == str(user.id)
