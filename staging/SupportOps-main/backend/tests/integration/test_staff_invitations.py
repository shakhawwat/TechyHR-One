from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.core.security import hash_password
from app.models.agent_queue_membership import AgentQueueMembership
from app.models.platform_access import PlatformAccess, PlatformAccessRole
from app.models.staff_invitation import StaffInvitation
from app.models.staff_lifecycle_audit_event import StaffLifecycleAuditEvent
from app.schemas.staff_invitation import StaffInvitationRead
from app.services.staff_invitation import StaffInvitationService
from app.models.support_agent import SupportAgentProfile
from app.models.support_queue import SupportQueue
from app.models.tenant import (
    LEGACY_TENANT_ID,
    Tenant,
    TenantMembership,
    TenantMembershipRole,
    TenantStatus,
)
from app.models.user import User, UserRole
from app.repositories.user import UserRepository
from app.services.firebase_identity import VerifiedFirebaseToken
from app.services.staff_invitation_delivery import StaffInvitationDeliveryService


PASSWORD = "StrongPassword123!"


def _login(client: TestClient, *, email: str) -> str:
    response = client.post(
        "/auth/login",
        data={"username": email, "password": PASSWORD},
    )
    assert response.status_code == 200
    return response.json()["access_token"]


def _headers(token: str, *, tenant_id: str | None = None) -> dict[str, str]:
    headers = {"Authorization": f"Bearer {token}"}
    if tenant_id:
        headers["X-Tenant-ID"] = tenant_id
    return headers


def _tenant_context(client: TestClient, *, headers: dict[str, str] | None = None) -> dict[str, object]:
    response = client.get("/auth/tenant-context", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


async def _create_user_identity(
    *,
    role: UserRole,
    is_active: bool = True,
    legacy_membership_role: TenantMembershipRole | None = None,
) -> dict[str, object]:
    email = f"invite-actor-{role}-{uuid4()}@example.com"
    async with AsyncSessionLocal() as session:
        user = await UserRepository(session).create(
            email=email,
            hashed_password=hash_password(PASSWORD),
            full_name=f"Invite {role.value}",
            role=role,
        )
        user.is_active = is_active
        if legacy_membership_role is not None:
            session.add(
                TenantMembership(
                    tenant_id=LEGACY_TENANT_ID,
                    user_id=user.id,
                    role=legacy_membership_role,
                    is_active=True,
                )
            )
        await session.commit()
        return {"id": str(user.id), "email": user.email}


def _create_user(
    client: TestClient,
    *,
    role: str,
    is_active: bool = True,
    with_legacy_membership: bool = False,
) -> dict[str, object]:
    user_role = UserRole(role)
    return client.portal.call(
        _create_user_identity,
        role=user_role,
        is_active=is_active,
        legacy_membership_role=(
            TenantMembershipRole(role) if with_legacy_membership else None
        ),
    )


def _create_invitation(
    client: TestClient,
    *,
    email: str,
    role: str = "support_agent",
    headers: dict[str, str] | None = None,
) -> dict[str, object]:
    response = client.post(
        "/staff/invitations",
        headers=headers,
        json={
            "email": email,
            "role": role,
            "expires_in_hours": 72,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _support_agent_profile_exists(*, tenant_id: str, user_id: str) -> bool:
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(SupportAgentProfile.id).where(
                SupportAgentProfile.tenant_id == UUID(tenant_id),
                SupportAgentProfile.user_id == UUID(user_id),
            )
        )
        return result.scalar_one_or_none() is not None


async def _create_support_queue(*, tenant_id: str) -> str:
    async with AsyncSessionLocal() as session:
        queue = SupportQueue(
            tenant_id=UUID(tenant_id),
            name=f"invite_queue_{uuid4().hex[:8]}",
            display_name="Invite Queue",
            is_active=True,
            max_active_assignments_per_agent=8,
        )
        session.add(queue)
        await session.commit()
        return str(queue.id)


async def _agent_profile_details(*, tenant_id: str, user_id: str) -> dict[str, object]:
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(SupportAgentProfile).where(
                SupportAgentProfile.tenant_id == UUID(tenant_id),
                SupportAgentProfile.user_id == UUID(user_id),
            )
        )
        profile = result.scalar_one()
        memberships = (
            await session.execute(
                select(AgentQueueMembership).where(
                    AgentQueueMembership.agent_profile_id == profile.id,
                )
            )
        ).scalars().all()
        return {
            "max_active_assignments": profile.max_active_assignments,
            "availability_status": profile.availability_status,
            "is_assignable": profile.is_assignable,
            "queue_memberships": [
                {
                    "queue_id": str(item.queue_id),
                    "skill_level": item.skill_level,
                    "responsibility_type": item.responsibility_type,
                    "is_active": item.is_active,
                }
                for item in memberships
            ],
        }


async def _create_tenant_for_admin(*, admin_user_id: str) -> str:
    return await _create_tenant_for_member(
        user_id=admin_user_id,
        role=TenantMembershipRole.ADMINISTRATOR,
    )


async def _create_tenant_for_member(
    *,
    user_id: str,
    role: TenantMembershipRole,
) -> str:
    async with AsyncSessionLocal() as session:
        tenant = Tenant(
            name=f"Invitation Test Tenant {uuid4()}",
            slug=f"invite-test-{uuid4()}",
            status=TenantStatus.ACTIVE,
        )
        session.add(tenant)
        await session.flush()
        session.add(
            TenantMembership(
                tenant_id=tenant.id,
                user_id=UUID(user_id),
                role=role,
                is_active=True,
            )
        )
        await session.commit()
        return str(tenant.id)


async def _grant_platform_access(*, user_id: str) -> None:
    async with AsyncSessionLocal() as session:
        session.add(
            PlatformAccess(
                user_id=UUID(user_id),
                role=PlatformAccessRole.PLATFORM_ADMIN,
                is_active=True,
                granted_reason="staff invitation authority regression test",
            )
        )
        await session.commit()


async def _set_user_state(
    *,
    email: str,
    is_active: bool | None = None,
    firebase_uid: str | None = None,
) -> str:
    async with AsyncSessionLocal() as session:
        result = await session.execute(select(User).where(User.email == email))
        user = result.scalar_one()
        if is_active is not None:
            user.is_active = is_active
        if firebase_uid is not None:
            user.firebase_uid = firebase_uid
        await session.commit()
        return str(user.id)


async def _set_invitation_expired(*, invitation_id: str) -> None:
    async with AsyncSessionLocal() as session:
        invitation = await session.get(StaffInvitation, UUID(invitation_id))
        assert invitation is not None
        invitation.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        await session.commit()


async def _create_inactive_membership(
    *,
    tenant_id: str,
    user_id: str,
    role: TenantMembershipRole = TenantMembershipRole.SUPPORT_AGENT,
) -> None:
    async with AsyncSessionLocal() as session:
        session.add(
            TenantMembership(
                tenant_id=UUID(tenant_id),
                user_id=UUID(user_id),
                role=role,
                is_active=False,
            )
        )
        await session.commit()


async def _membership_state(*, tenant_id: str, user_id: str) -> tuple[bool, str] | None:
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(TenantMembership).where(
                TenantMembership.tenant_id == UUID(tenant_id),
                TenantMembership.user_id == UUID(user_id),
            )
        )
        membership = result.scalar_one_or_none()
        if membership is None:
            return None
        return membership.is_active, membership.role.value


async def _membership_count(*, tenant_id: str, user_id: str) -> int:
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(TenantMembership).where(
                TenantMembership.tenant_id == UUID(tenant_id),
                TenantMembership.user_id == UUID(user_id),
            )
        )
        return len(result.scalars().all())


async def _invitation_status(*, invitation_id: str) -> str:
    async with AsyncSessionLocal() as session:
        invitation = await session.get(StaffInvitation, UUID(invitation_id))
        assert invitation is not None
        return invitation.status


async def _expire_invitation_for_list(*, invitation_id: str) -> None:
    async with AsyncSessionLocal() as session:
        invitation = await session.get(StaffInvitation, UUID(invitation_id))
        assert invitation is not None
        invitation.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        await session.commit()


async def _list_and_serialize_invitations(*, tenant_id: str) -> list[StaffInvitationRead]:
    async with AsyncSessionLocal() as session:
        invitations = await StaffInvitationService(session).list_invitations(
            tenant_id=UUID(tenant_id),
        )
        return [StaffInvitationRead.model_validate(item) for item in invitations]


def test_admin_can_create_list_and_revoke_staff_invitation(
    client: TestClient,
) -> None:
    email = f"invitee-{uuid4()}@example.com"
    actor_user_id = client.get("/auth/me").json()["user"]["id"]
    created = _create_invitation(client, email=email)

    assert created["invitation"]["invited_email"] == email
    assert created["invitation"]["intended_role"] == "support_agent"
    assert created["invitation"]["status"] == "pending"
    assert created["invitation"]["delivery_status"] == "copy_link"
    assert created["delivery_status"] == "copy_link"
    assert created["invitation_url"].startswith("http://localhost:3000/invite/accept?")
    assert len(created["invitation_token"]) >= 32

    listed = client.get("/staff/invitations")
    assert listed.status_code == 200
    assert any(item["id"] == created["invitation"]["id"] for item in listed.json())

    revoked = client.post(
        f"/staff/invitations/{created['invitation']['id']}/revoke"
    )
    assert revoked.status_code == 200
    assert revoked.json()["status"] == "revoked"

    events = client.portal.call(
        _staff_lifecycle_events_for_invitation,
        invitation_id=created["invitation"]["id"],
    )
    assert [event["event_type"] for event in events] == [
        "invitation_created",
        "invitation_revoked",
    ]
    assert all(event["tenant_id"] == created["invitation"]["tenant_id"] for event in events)
    assert all(event["actor_user_id"] == actor_user_id for event in events)
    assert all(event["invitation_id"] == created["invitation"]["id"] for event in events)
    assert all(event["new_role"] == "support_agent" for event in events)
    assert all("token" not in str(event["metadata_json"]).lower() for event in events)


def test_list_staff_invitations_serializes_expired_rows_after_commit(
    client: TestClient,
) -> None:
    email = f"expired-invite-{uuid4()}@example.com"
    created = _create_invitation(client, email=email)
    invitation = created["invitation"]
    invitation_id = invitation["id"]
    tenant_id = invitation["tenant_id"]

    client.portal.call(_expire_invitation_for_list, invitation_id=invitation_id)

    serialized = client.portal.call(
        _list_and_serialize_invitations,
        tenant_id=tenant_id,
    )
    matching = [item for item in serialized if str(item.id) == invitation_id]
    assert len(matching) == 1
    assert matching[0].status == "expired"
    assert matching[0].created_at is not None
    assert matching[0].updated_at is not None
    assert matching[0].expires_at is not None
    assert matching[0].accepted_at is None
    assert matching[0].revoked_at is None
    assert matching[0].delivery_status == "copy_link"

    listed = client.get("/staff/invitations")
    assert listed.status_code == 200, listed.text
    listed_invitation = next(
        item for item in listed.json() if item["id"] == invitation_id
    )
    assert listed_invitation["status"] == "expired"
    assert listed_invitation["updated_at"]
    assert listed_invitation["created_at"]
    assert listed_invitation["expires_at"]


async def _invitation_record(*, invitation_id: str) -> dict[str, object]:
    async with AsyncSessionLocal() as session:
        invitation = await session.get(StaffInvitation, UUID(invitation_id))
        assert invitation is not None
        return {
            "token_hash": invitation.token_hash,
            "delivery_status": invitation.delivery_status,
            "delivery_error": invitation.delivery_error,
        }


async def _staff_lifecycle_events_for_invitation(
    *,
    invitation_id: str,
) -> list[dict[str, object]]:
    async with AsyncSessionLocal() as session:
        events = (
            await session.execute(
                select(StaffLifecycleAuditEvent)
                .where(StaffLifecycleAuditEvent.invitation_id == UUID(invitation_id))
                .order_by(StaffLifecycleAuditEvent.created_at, StaffLifecycleAuditEvent.id)
            )
        ).scalars().all()
        return [
            {
                "event_type": event.event_type,
                "tenant_id": str(event.tenant_id),
                "actor_user_id": str(event.actor_user_id) if event.actor_user_id else None,
                "subject_user_id": str(event.subject_user_id) if event.subject_user_id else None,
                "membership_id": str(event.membership_id) if event.membership_id else None,
                "invitation_id": str(event.invitation_id) if event.invitation_id else None,
                "old_role": event.old_role,
                "new_role": event.new_role,
                "metadata_json": event.metadata_json,
            }
            for event in events
        ]


def test_invitation_preview_exposes_safe_landing_metadata(client: TestClient) -> None:
    email = f"preview-{uuid4()}@example.com"
    created = _create_invitation(client, email=email)

    preview = client.post(
        "/staff/invitations/preview",
        json={"invitation_token": created["invitation_token"]},
    )
    assert preview.status_code == 200, preview.text
    assert preview.json()["invited_email"] == email
    assert preview.json()["workspace_name"]
    assert preview.json()["role"] == "support_agent"
    assert preview.json()["expires_at"]
    assert "invitation_token" not in preview.json()


def test_invitation_delivery_provider_success_records_truthful_email_status(
    client: TestClient,
    monkeypatch,
) -> None:
    calls: list[dict[str, str]] = []
    monkeypatch.setattr(
        "app.services.staff_invitation_delivery.settings.staff_invitation_email_provider",
        "resend",
    )
    monkeypatch.setattr(
        "app.services.staff_invitation_delivery.settings.resend_api_key",
        "test-api-key",
    )
    monkeypatch.setattr(
        "app.services.staff_invitation_delivery.settings.email_from",
        "SupportOps <support@example.com>",
    )

    async def fake_send(self, **kwargs):
        calls.append(kwargs)

    monkeypatch.setattr(
        StaffInvitationDeliveryService,
        "_send_resend_email",
        fake_send,
    )

    email = f"email-success-{uuid4()}@example.com"
    created = _create_invitation(client, email=email)

    assert created["delivery_status"] == "sent"
    assert created["delivery_error"] is None
    assert calls
    assert calls[0]["to_email"] == email
    assert calls[0]["subject"].startswith("You're invited to join ")
    assert " on SupportOps" in calls[0]["subject"]
    assert "Support Agent" in calls[0]["html"]
    assert "Accept invitation" in calls[0]["html"]
    assert created["invitation_url"] in calls[0]["html"]
    assert email not in calls[0]["html"]
    assert created["invitation_token"] not in client.get("/staff/invitations").text


def test_invitation_delivery_provider_failure_keeps_copy_link_token_usable(
    client: TestClient,
    monkeypatch,
) -> None:
    monkeypatch.setattr(
        "app.services.staff_invitation_delivery.settings.staff_invitation_email_provider",
        "resend",
    )
    monkeypatch.setattr(
        "app.services.staff_invitation_delivery.settings.resend_api_key",
        "test-api-key",
    )
    monkeypatch.setattr(
        "app.services.staff_invitation_delivery.settings.email_from",
        "SupportOps <support@example.com>",
    )

    async def fail_send(self, **kwargs):
        raise RuntimeError("provider unavailable")

    monkeypatch.setattr(
        StaffInvitationDeliveryService,
        "_send_resend_email",
        fail_send,
    )

    email = f"email-failure-{uuid4()}@example.com"
    created = _create_invitation(client, email=email)
    assert created["delivery_status"] == "failed"
    assert "provider unavailable" in created["delivery_error"]

    monkeypatch.setattr(
        "app.api.v1.staff_invitations.firebase_token_verifier.verify",
        lambda token: VerifiedFirebaseToken(
            uid=f"firebase-{uuid4()}",
            email=email,
            email_verified=True,
        ),
    )
    exchange = client.post(
        "/staff/invitations/exchange",
        headers={"Authorization": "Bearer test-firebase-token"},
        json={"invitation_token": created["invitation_token"]},
    )
    assert exchange.status_code == 200, exchange.text


def test_plaintext_invitation_token_is_not_persisted(client: TestClient) -> None:
    created = _create_invitation(client, email=f"token-storage-{uuid4()}@example.com")
    record = client.portal.call(
        _invitation_record,
        invitation_id=created["invitation"]["id"],
    )
    assert record["token_hash"] != created["invitation_token"]
    assert created["invitation_token"] not in str(record)


def test_resend_reissues_token_and_invalidates_previous_token(
    client: TestClient,
    monkeypatch,
) -> None:
    actor_user_id = client.get("/auth/me").json()["user"]["id"]
    email = f"resend-{uuid4()}@example.com"
    created = _create_invitation(client, email=email)
    old_token = created["invitation_token"]

    resent = client.post(
        f"/staff/invitations/{created['invitation']['id']}/resend",
        json={"expires_in_hours": 72},
    )
    assert resent.status_code == 200, resent.text
    body = resent.json()
    assert body["invitation"]["id"] == created["invitation"]["id"]
    assert body["invitation_token"] != old_token
    assert body["invitation"]["reissued_at"] is not None
    assert body["delivery_status"] == "copy_link"
    events = client.portal.call(
        _staff_lifecycle_events_for_invitation,
        invitation_id=created["invitation"]["id"],
    )
    assert [event["event_type"] for event in events] == [
        "invitation_created",
        "invitation_reissued",
    ]
    assert all(event["actor_user_id"] == actor_user_id for event in events)
    assert all("token" not in str(event["metadata_json"]).lower() for event in events)

    monkeypatch.setattr(
        "app.api.v1.staff_invitations.firebase_token_verifier.verify",
        lambda token: VerifiedFirebaseToken(
            uid=f"firebase-{uuid4()}",
            email=email,
            email_verified=True,
        ),
    )

    old_response = client.post(
        "/staff/invitations/exchange",
        headers={"Authorization": "Bearer test-firebase-token"},
        json={"invitation_token": old_token},
    )
    assert old_response.status_code == 404

    new_response = client.post(
        "/staff/invitations/exchange",
        headers={"Authorization": "Bearer test-firebase-token"},
        json={"invitation_token": body["invitation_token"]},
    )
    assert new_response.status_code == 200, new_response.text


def test_duplicate_active_invitation_is_rejected(client: TestClient) -> None:
    email = f"duplicate-invite-{uuid4()}@example.com"
    _create_invitation(client, email=email)

    duplicate = client.post(
        "/staff/invitations",
        json={"email": email, "role": "support_agent", "expires_in_hours": 72},
    )
    assert duplicate.status_code == 409


def test_administrator_can_invite_all_staff_roles(client: TestClient) -> None:
    for role in ("support_agent", "supervisor", "administrator"):
        response = client.post(
            "/staff/invitations",
            json={
                "email": f"admin-invites-{role}-{uuid4()}@example.com",
                "role": role,
                "expires_in_hours": 72,
            },
        )
        assert response.status_code == 201, response.text
        assert response.json()["invitation"]["intended_role"] == role


def test_supervisor_can_invite_support_agent_but_not_supervisor(
    client: TestClient,
) -> None:
    supervisor = _create_user(
        client,
        role="supervisor",
        with_legacy_membership=True,
    )
    token = _login(client, email=str(supervisor["email"]))
    headers = _headers(token)

    allowed = client.post(
        "/staff/invitations",
        headers=headers,
        json={
            "email": f"agent-{uuid4()}@example.com",
            "role": "support_agent",
        },
    )
    assert allowed.status_code == 201
    resent = client.post(
        f"/staff/invitations/{allowed.json()['invitation']['id']}/resend",
        headers=headers,
        json={"expires_in_hours": 72},
    )
    assert resent.status_code == 200, resent.text

    forbidden = client.post(
        "/staff/invitations",
        headers=headers,
        json={
            "email": f"supervisor-{uuid4()}@example.com",
            "role": "supervisor",
        },
    )
    assert forbidden.status_code == 422

    forbidden_admin = client.post(
        "/staff/invitations",
        headers=headers,
        json={
            "email": f"administrator-{uuid4()}@example.com",
            "role": "administrator",
        },
    )
    assert forbidden_admin.status_code == 422

    admin_created_supervisor = _create_invitation(
        client,
        email=f"higher-role-{uuid4()}@example.com",
        role="supervisor",
    )
    forbidden_resend = client.post(
        f"/staff/invitations/{admin_created_supervisor['invitation']['id']}/resend",
        headers=headers,
        json={"expires_in_hours": 72},
    )
    assert forbidden_resend.status_code == 422
    forbidden_revoke = client.post(
        f"/staff/invitations/{admin_created_supervisor['invitation']['id']}/revoke",
        headers=headers,
    )
    assert forbidden_revoke.status_code == 422


def test_supervisor_cannot_invite_into_another_tenant(client: TestClient) -> None:
    supervisor = _create_user(
        client,
        role="supervisor",
    )
    tenant_a = client.portal.call(
        _create_tenant_for_member,
        user_id=str(supervisor["id"]),
        role=TenantMembershipRole.SUPERVISOR,
    )
    admin = client.get("/auth/me")
    assert admin.status_code == 200
    tenant_b = client.portal.call(
        _create_tenant_for_admin,
        admin_user_id=str(admin.json()["user"]["id"]),
    )
    token = _login(client, email=str(supervisor["email"]))

    allowed = client.post(
        "/staff/invitations",
        headers=_headers(token, tenant_id=tenant_a),
        json={
            "email": f"tenant-a-agent-{uuid4()}@example.com",
            "role": "support_agent",
        },
    )
    assert allowed.status_code == 201, allowed.text

    denied = client.post(
        "/staff/invitations",
        headers=_headers(token, tenant_id=tenant_b),
        json={
            "email": f"tenant-b-agent-{uuid4()}@example.com",
            "role": "support_agent",
        },
    )
    assert denied.status_code == 403


def test_support_agent_cannot_manage_staff_invitations(client: TestClient) -> None:
    agent = _create_user(
        client,
        role="support_agent",
        with_legacy_membership=True,
    )
    token = _login(client, email=str(agent["email"]))
    headers = _headers(token)

    response = client.post(
        "/staff/invitations",
        headers=headers,
        json={
            "email": f"blocked-{uuid4()}@example.com",
            "role": "support_agent",
        },
    )
    assert response.status_code == 403


def test_customer_and_platform_access_alone_cannot_manage_staff_invitations(
    client: TestClient,
) -> None:
    customer = _create_user(
        client,
        role="customer",
        with_legacy_membership=True,
    )
    customer_token = _login(client, email=str(customer["email"]))
    customer_response = client.post(
        "/staff/invitations",
        headers=_headers(customer_token),
        json={
            "email": f"customer-blocked-{uuid4()}@example.com",
            "role": "support_agent",
        },
    )
    assert customer_response.status_code == 403

    platform_user = _create_user(
        client,
        role="administrator",
    )
    client.portal.call(_grant_platform_access, user_id=str(platform_user["id"]))
    platform_token = _login(client, email=str(platform_user["email"]))
    platform_response = client.post(
        "/staff/invitations",
        headers=_headers(platform_token),
        json={
            "email": f"platform-blocked-{uuid4()}@example.com",
            "role": "support_agent",
        },
    )
    assert platform_response.status_code == 403


def test_exchange_creates_firebase_linked_user_tenant_membership_and_agent_profile(
    client: TestClient,
    monkeypatch,
) -> None:
    email = f"firebase-invitee-{uuid4()}@example.com"
    created = _create_invitation(client, email=email)
    invitation_token = str(created["invitation_token"])
    firebase_uid = f"firebase-{uuid4()}"

    monkeypatch.setattr(
        "app.api.v1.staff_invitations.firebase_token_verifier.verify",
        lambda token: VerifiedFirebaseToken(
            uid=firebase_uid,
            email=email,
            email_verified=True,
        ),
    )

    response = client.post(
        "/staff/invitations/exchange",
        headers={"Authorization": "Bearer test-firebase-token"},
        json={
            "invitation_token": invitation_token,
            "full_name": "Invited Support Agent",
        },
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["tenant_id"] == created["invitation"]["tenant_id"]
    assert body["role"] == "support_agent"
    assert body["invitation_id"] == created["invitation"]["id"]
    assert client.portal.call(
        _support_agent_profile_exists,
        tenant_id=body["tenant_id"],
        user_id=body["user_id"],
    )
    events = client.portal.call(
        _staff_lifecycle_events_for_invitation,
        invitation_id=created["invitation"]["id"],
    )
    assert [event["event_type"] for event in events] == [
        "invitation_created",
        "invitation_accepted",
    ]
    assert events[-1]["actor_user_id"] == body["user_id"]
    assert events[-1]["subject_user_id"] == body["user_id"]
    assert events[-1]["membership_id"] == body["membership_id"]
    assert events[-1]["new_role"] == "support_agent"
    assert all("token" not in str(event["metadata_json"]).lower() for event in events)

    reused = client.post(
        "/staff/invitations/exchange",
        headers={"Authorization": "Bearer test-firebase-token"},
        json={"invitation_token": invitation_token},
    )
    assert reused.status_code == 422


def test_exchange_applies_support_agent_queue_and_capacity_provisioning(
    client: TestClient,
    monkeypatch,
) -> None:
    tenant_id = str(_tenant_context(client)["tenant_id"])
    queue_id = client.portal.call(_create_support_queue, tenant_id=tenant_id)
    email = f"provisioned-agent-{uuid4()}@example.com"

    created_response = client.post(
        "/staff/invitations",
        json={
            "email": email,
            "role": "support_agent",
            "expires_in_hours": 72,
            "support_agent": {
                "availability_status": "offline",
                "is_assignable": True,
                "max_active_assignments": 4,
                "queue_memberships": [
                    {
                        "queue_id": queue_id,
                        "skill_level": "senior",
                        "responsibility_type": "primary",
                        "is_active": True,
                    }
                ],
            },
        },
    )
    assert created_response.status_code == 201, created_response.text
    created = created_response.json()

    monkeypatch.setattr(
        "app.api.v1.staff_invitations.firebase_token_verifier.verify",
        lambda token: VerifiedFirebaseToken(
            uid=f"firebase-{uuid4()}",
            email=email,
            email_verified=True,
        ),
    )
    exchanged = client.post(
        "/staff/invitations/exchange",
        headers={"Authorization": "Bearer test-firebase-token"},
        json={"invitation_token": created["invitation_token"]},
    )
    assert exchanged.status_code == 200, exchanged.text
    details = client.portal.call(
        _agent_profile_details,
        tenant_id=tenant_id,
        user_id=exchanged.json()["user_id"],
    )
    assert details["max_active_assignments"] == 4
    assert details["queue_memberships"] == [
        {
            "queue_id": queue_id,
            "skill_level": "senior",
            "responsibility_type": "primary",
            "is_active": True,
        }
    ]


def test_revoked_invitation_cannot_be_exchanged(
    client: TestClient,
    monkeypatch,
) -> None:
    email = f"revoked-{uuid4()}@example.com"
    created = _create_invitation(client, email=email)
    invitation_id = created["invitation"]["id"]

    revoked = client.post(f"/staff/invitations/{invitation_id}/revoke")
    assert revoked.status_code == 200

    monkeypatch.setattr(
        "app.api.v1.staff_invitations.firebase_token_verifier.verify",
        lambda token: VerifiedFirebaseToken(
            uid=f"firebase-{uuid4()}",
            email=email,
            email_verified=True,
        ),
    )

    response = client.post(
        "/staff/invitations/exchange",
        headers={"Authorization": "Bearer test-firebase-token"},
        json={"invitation_token": created["invitation_token"]},
    )
    assert response.status_code == 422


def test_expired_invitation_cannot_be_exchanged(
    client: TestClient,
    monkeypatch,
) -> None:
    email = f"expired-{uuid4()}@example.com"
    created = _create_invitation(client, email=email)
    client.portal.call(
        _set_invitation_expired,
        invitation_id=str(created["invitation"]["id"]),
    )

    monkeypatch.setattr(
        "app.api.v1.staff_invitations.firebase_token_verifier.verify",
        lambda token: VerifiedFirebaseToken(
            uid=f"firebase-{uuid4()}",
            email=email,
            email_verified=True,
        ),
    )

    response = client.post(
        "/staff/invitations/exchange",
        headers={"Authorization": "Bearer test-firebase-token"},
        json={"invitation_token": created["invitation_token"]},
    )
    assert response.status_code == 422


def test_exchange_rejects_verified_email_mismatch(
    client: TestClient,
    monkeypatch,
) -> None:
    invited_email = f"expected-{uuid4()}@example.com"
    created = _create_invitation(client, email=invited_email)

    monkeypatch.setattr(
        "app.api.v1.staff_invitations.firebase_token_verifier.verify",
        lambda token: VerifiedFirebaseToken(
            uid=f"firebase-{uuid4()}",
            email=f"wrong-{uuid4()}@example.com",
            email_verified=True,
        ),
    )

    response = client.post(
        "/staff/invitations/exchange",
        headers={"Authorization": "Bearer test-firebase-token"},
        json={"invitation_token": created["invitation_token"]},
    )
    assert response.status_code == 422


def test_exchange_requires_verified_firebase_email(
    client: TestClient,
    monkeypatch,
) -> None:
    email = f"unverified-{uuid4()}@example.com"
    created = _create_invitation(client, email=email)

    monkeypatch.setattr(
        "app.api.v1.staff_invitations.firebase_token_verifier.verify",
        lambda token: VerifiedFirebaseToken(
            uid=f"firebase-{uuid4()}",
            email=email,
            email_verified=False,
        ),
    )

    response = client.post(
        "/staff/invitations/exchange",
        headers={"Authorization": "Bearer test-firebase-token"},
        json={"invitation_token": created["invitation_token"]},
    )
    assert response.status_code == 422


def test_inactive_existing_user_cannot_accept_invitation(
    client: TestClient,
    monkeypatch,
) -> None:
    admin = client.get("/auth/me")
    assert admin.status_code == 200
    admin_user_id = str(admin.json()["user"]["id"])
    tenant_id = client.portal.call(
        _create_tenant_for_admin,
        admin_user_id=admin_user_id,
    )
    admin_token = str(client.headers["authorization"]).split(" ", 1)[1]

    existing = _create_user(
        client,
        role="support_agent",
        is_active=False,
    )
    email = str(existing["email"])
    created = _create_invitation(
        client,
        email=email,
        headers=_headers(admin_token, tenant_id=tenant_id),
    )
    monkeypatch.setattr(
        "app.api.v1.staff_invitations.firebase_token_verifier.verify",
        lambda token: VerifiedFirebaseToken(
            uid=f"firebase-{uuid4()}",
            email=email,
            email_verified=True,
        ),
    )

    response = client.post(
        "/staff/invitations/exchange",
        headers={"Authorization": "Bearer test-firebase-token"},
        json={"invitation_token": created["invitation_token"]},
    )
    assert response.status_code == 422
    assert client.portal.call(
        _invitation_status,
        invitation_id=str(created["invitation"]["id"]),
    ) == "pending"


def test_firebase_uid_collision_is_rejected(
    client: TestClient,
    monkeypatch,
) -> None:
    occupied = _create_user(client, role="support_agent")
    collision_uid = f"firebase-{uuid4()}"
    client.portal.call(
        _set_user_state,
        email=str(occupied["email"]),
        firebase_uid=collision_uid,
    )

    invited_email = f"collision-target-{uuid4()}@example.com"
    created = _create_invitation(client, email=invited_email)

    monkeypatch.setattr(
        "app.api.v1.staff_invitations.firebase_token_verifier.verify",
        lambda token: VerifiedFirebaseToken(
            uid=collision_uid,
            email=invited_email,
            email_verified=True,
        ),
    )

    response = client.post(
        "/staff/invitations/exchange",
        headers={"Authorization": "Bearer test-firebase-token"},
        json={"invitation_token": created["invitation_token"]},
    )
    assert response.status_code == 409


def test_existing_user_can_join_another_tenant_without_legacy_provisioning(
    client: TestClient,
    monkeypatch,
) -> None:
    admin = client.get("/auth/me")
    assert admin.status_code == 200
    tenant_id = client.portal.call(
        _create_tenant_for_admin,
        admin_user_id=str(admin.json()["user"]["id"]),
    )

    existing = _create_user(client, role="support_agent")
    existing_email = str(existing["email"])
    admin_token = str(client.headers["authorization"]).split(" ", 1)[1]
    tenant_headers = _headers(admin_token, tenant_id=tenant_id)
    created = _create_invitation(
        client,
        email=existing_email,
        headers=tenant_headers,
    )
    assert client.portal.call(
        _membership_state,
        tenant_id=tenant_id,
        user_id=str(existing["id"]),
    ) is None
    assert client.portal.call(
        _membership_state,
        tenant_id=str(LEGACY_TENANT_ID),
        user_id=str(existing["id"]),
    ) is None

    firebase_uid = f"firebase-{uuid4()}"
    monkeypatch.setattr(
        "app.api.v1.staff_invitations.firebase_token_verifier.verify",
        lambda token: VerifiedFirebaseToken(
            uid=firebase_uid,
            email=existing_email,
            email_verified=True,
        ),
    )

    response = client.post(
        "/staff/invitations/exchange",
        headers={"Authorization": "Bearer test-firebase-token"},
        json={"invitation_token": created["invitation_token"]},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["tenant_id"] == tenant_id
    assert body["user_id"] == existing["id"]
    assert client.portal.call(
        _membership_state,
        tenant_id=tenant_id,
        user_id=str(existing["id"]),
    ) == (True, "support_agent")
    assert client.portal.call(
        _membership_state,
        tenant_id=str(LEGACY_TENANT_ID),
        user_id=str(existing["id"]),
    ) is None
    assert client.portal.call(
        _invitation_status,
        invitation_id=str(created["invitation"]["id"]),
    ) == "accepted"
    assert client.portal.call(
        _support_agent_profile_exists,
        tenant_id=tenant_id,
        user_id=str(existing["id"]),
    )


def test_inactive_membership_is_reactivated_on_valid_invitation(
    client: TestClient,
    monkeypatch,
) -> None:
    admin = client.get("/auth/me")
    assert admin.status_code == 200
    tenant_id = client.portal.call(
        _create_tenant_for_admin,
        admin_user_id=str(admin.json()["user"]["id"]),
    )

    existing = _create_user(client, role="support_agent")
    existing_email = str(existing["email"])
    existing_user_id = str(existing["id"])
    client.portal.call(
        _create_inactive_membership,
        tenant_id=tenant_id,
        user_id=existing_user_id,
    )
    assert client.portal.call(
        _membership_count,
        tenant_id=tenant_id,
        user_id=existing_user_id,
    ) == 1
    assert client.portal.call(
        _membership_state,
        tenant_id=str(LEGACY_TENANT_ID),
        user_id=existing_user_id,
    ) is None

    admin_token = str(client.headers["authorization"]).split(" ", 1)[1]
    created = _create_invitation(
        client,
        email=existing_email,
        headers=_headers(admin_token, tenant_id=tenant_id),
    )

    monkeypatch.setattr(
        "app.api.v1.staff_invitations.firebase_token_verifier.verify",
        lambda token: VerifiedFirebaseToken(
            uid=f"firebase-{uuid4()}",
            email=existing_email,
            email_verified=True,
        ),
    )

    response = client.post(
        "/staff/invitations/exchange",
        headers={"Authorization": "Bearer test-firebase-token"},
        json={"invitation_token": created["invitation_token"]},
    )
    assert response.status_code == 200, response.text
    assert client.portal.call(
        _membership_state,
        tenant_id=tenant_id,
        user_id=existing_user_id,
    ) == (True, "support_agent")
    assert client.portal.call(
        _membership_count,
        tenant_id=tenant_id,
        user_id=existing_user_id,
    ) == 1
    assert client.portal.call(
        _membership_state,
        tenant_id=str(LEGACY_TENANT_ID),
        user_id=existing_user_id,
    ) is None
    assert client.portal.call(
        _invitation_status,
        invitation_id=str(created["invitation"]["id"]),
    ) == "accepted"


def test_cross_tenant_invitation_revoke_isolated(client: TestClient) -> None:
    admin = client.get("/auth/me")
    assert admin.status_code == 200
    tenant_id = client.portal.call(
        _create_tenant_for_admin,
        admin_user_id=str(admin.json()["user"]["id"]),
    )
    admin_token = str(client.headers["authorization"]).split(" ", 1)[1]
    created = _create_invitation(
        client,
        email=f"tenant-isolation-{uuid4()}@example.com",
        headers=_headers(admin_token, tenant_id=tenant_id),
    )

    legacy_tenant_headers = _headers(
        admin_token,
        tenant_id="00000000-0000-0000-0000-000000000001",
    )
    response = client.post(
        f"/staff/invitations/{created['invitation']['id']}/revoke",
        headers=legacy_tenant_headers,
    )
    assert response.status_code == 404
