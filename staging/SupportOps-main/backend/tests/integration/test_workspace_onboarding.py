from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.core.database import AsyncSessionLocal
from app.core.security import hash_password
from app.models.platform_access import PlatformAccess
from app.models.company_profile import CompanyProfile
from app.models.conversation import Conversation
from app.models.subscription import Subscription, SubscriptionPlan
from app.models.support_agent import SupportAgentProfile
from app.models.support_queue import SupportQueue
from app.models.tenant import (
    LEGACY_TENANT_ID,
    TenantMembership,
    TenantMembershipRole,
    TenantStatus,
)
from app.models.user import UserRole
from app.repositories.user import UserRepository


PASSWORD = "StrongPassword123!"


async def _create_user_identity(
    *,
    role: UserRole = UserRole.CUSTOMER,
    firebase_uid: str | None = None,
) -> dict[str, str]:
    email = f"workspace-owner-{uuid4()}@example.com"
    async with AsyncSessionLocal() as session:
        user = await UserRepository(session).create(
            email=email,
            hashed_password=hash_password(PASSWORD),
            full_name="Workspace Owner",
            role=role,
        )
        user.firebase_uid = firebase_uid
        await session.commit()
        return {"id": str(user.id), "email": user.email}


def _create_user(
    client: TestClient,
    *,
    role: UserRole = UserRole.CUSTOMER,
    firebase_uid: str | None = None,
) -> dict[str, str]:
    return client.portal.call(
        _create_user_identity,
        role=role,
        firebase_uid=firebase_uid,
    )


def _login(client: TestClient, *, email: str) -> str:
    response = client.post(
        "/auth/login",
        data={"username": email, "password": PASSWORD},
    )
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def _headers(token: str, *, tenant_id: str | None = None) -> dict[str, str]:
    headers = {"Authorization": f"Bearer {token}"}
    if tenant_id is not None:
        headers["X-Tenant-ID"] = tenant_id
    return headers


def _create_workspace(
    client: TestClient,
    *,
    token: str,
    name: str = "Acme Support",
    slug: str | None = None,
):
    payload: dict[str, object] = {"name": name}
    if slug is not None:
        payload["slug"] = slug
    response = client.post(
        "/workspaces",
        headers=_headers(token),
        json=payload,
    )
    assert response.status_code == 201, response.text
    return response.json()


def _unique_workspace_name(prefix: str) -> str:
    return f"{prefix} {uuid4().hex[:8]}"


async def _tenant_counts(
    *,
    tenant_id: str,
    user_id: str,
) -> dict[str, int]:
    async with AsyncSessionLocal() as session:
        values: dict[str, int] = {}
        values["owner_admin_memberships"] = int(
            (
                await session.execute(
                    select(func.count(TenantMembership.id)).where(
                        TenantMembership.tenant_id == UUID(tenant_id),
                        TenantMembership.user_id == UUID(user_id),
                        TenantMembership.role == TenantMembershipRole.ADMINISTRATOR,
                        TenantMembership.is_active.is_(True),
                    )
                )
            ).scalar_one()
        )
        values["legacy_memberships"] = int(
            (
                await session.execute(
                    select(func.count(TenantMembership.id)).where(
                        TenantMembership.tenant_id == LEGACY_TENANT_ID,
                        TenantMembership.user_id == UUID(user_id),
                    )
                )
            ).scalar_one()
        )
        values["support_queues"] = int(
            (
                await session.execute(
                    select(func.count(SupportQueue.id)).where(
                        SupportQueue.tenant_id == UUID(tenant_id),
                        SupportQueue.name == "general_support",
                        SupportQueue.is_active.is_(True),
                    )
                )
            ).scalar_one()
        )
        values["support_agent_profiles"] = int(
            (
                await session.execute(
                    select(func.count(SupportAgentProfile.id)).where(
                        SupportAgentProfile.tenant_id == UUID(tenant_id),
                        SupportAgentProfile.user_id == UUID(user_id),
                    )
                )
            ).scalar_one()
        )
        values["platform_access"] = int(
            (
                await session.execute(
                    select(func.count(PlatformAccess.id)).where(
                        PlatformAccess.user_id == UUID(user_id),
                    )
                )
            ).scalar_one()
        )
        values["subscriptions"] = int(
            (
                await session.execute(
                    select(func.count(Subscription.id)).where(
                        Subscription.tenant_id == UUID(tenant_id),
                    )
                )
            ).scalar_one()
        )
        return values


async def _company_profile_for_tenant(
    *,
    tenant_id: str,
) -> CompanyProfile | None:
    async with AsyncSessionLocal() as session:
        return (
            await session.execute(
                select(CompanyProfile).where(
                    CompanyProfile.tenant_id == UUID(tenant_id)
                )
            )
        ).scalar_one_or_none()


async def _add_tenant_membership(
    *,
    tenant_id: str,
    user_id: str,
    role: TenantMembershipRole,
) -> None:
    async with AsyncSessionLocal() as session:
        session.add(
            TenantMembership(
                tenant_id=UUID(tenant_id),
                user_id=UUID(user_id),
                role=role,
                is_active=True,
            )
        )
        await session.commit()


async def _set_subscription_plan(
    *,
    tenant_id: str,
    plan: SubscriptionPlan,
) -> None:
    async with AsyncSessionLocal() as session:
        subscription = (
            await session.execute(
                select(Subscription).where(
                    Subscription.tenant_id == UUID(tenant_id)
                )
            )
        ).scalar_one()
        subscription.plan = plan
        await session.commit()


async def _conversation_support_channel_id(
    *,
    conversation_id: str,
) -> str | None:
    async with AsyncSessionLocal() as session:
        conversation = await session.get(Conversation, UUID(conversation_id))
        if conversation is None or conversation.support_channel_id is None:
            return None
        return str(conversation.support_channel_id)


def _knowledge_payload(
    *,
    slug: str,
) -> dict[str, object]:
    return {
        "title": "Onboarding Support Policy",
        "slug": slug,
        "description": "Support policy for onboarding readiness.",
        "document_type": "faq",
        "source_name": "Onboarding guide",
        "mime_type": "text/plain",
        "original_content": (
            "Onboarding knowledge policy.\n\n"
            "Customers can ask about order status, refunds, and "
            "shipping delays. Support should answer using verified "
            f"company policy marker {slug}."
        ),
        "language": "en",
        "tags": ["onboarding", "support"],
        "document_metadata": {"source": "test"},
    }


def test_workspace_owner_signup_provisions_tenant_admin_and_baseline_queue(
    client: TestClient,
) -> None:
    user = _create_user(
        client,
        role=UserRole.CUSTOMER,
        firebase_uid=f"firebase-owner-{uuid4()}",
    )
    token = _login(client, email=user["email"])
    workspace_name = _unique_workspace_name("Acme Support")

    response = _create_workspace(
        client,
        token=token,
        name=workspace_name,
    )

    tenant = response["tenant"]
    membership = response["membership"]
    context = response["tenant_context"]
    assert tenant["name"] == workspace_name
    assert tenant["slug"].startswith("acme-support-")
    assert tenant["status"] == TenantStatus.ACTIVE
    assert membership["role"] == TenantMembershipRole.ADMINISTRATOR
    assert membership["is_active"] is True
    assert context["role"] == TenantMembershipRole.ADMINISTRATOR
    assert context["tenant_id"] == tenant["id"]

    counts = client.portal.call(
        _tenant_counts,
        tenant_id=tenant["id"],
        user_id=user["id"],
    )
    assert counts == {
        "owner_admin_memberships": 1,
        "legacy_memberships": 0,
        "support_queues": 1,
        "support_agent_profiles": 0,
        "platform_access": 0,
        "subscriptions": 1,
    }

    subscription = response["subscription"]
    assert subscription["plan"] == "business"
    assert subscription["status"] == "trialing"
    assert subscription["trial_days_remaining"] == 14
    assert subscription["billing_provider"] is None

    me_response = client.get("/auth/me", headers=_headers(token))
    assert me_response.status_code == 200
    assert me_response.json()["user"]["role"] == UserRole.CUSTOMER


def test_created_workspace_is_discoverable_and_tenant_context_auto_resolves_single_membership(
    client: TestClient,
) -> None:
    user = _create_user(client)
    token = _login(client, email=user["email"])
    created = _create_workspace(
        client,
        token=token,
        name=_unique_workspace_name("Solo Workspace"),
    )

    memberships = client.get("/auth/tenant-memberships", headers=_headers(token))
    assert memberships.status_code == 200
    handoff = memberships.json()
    assert handoff["membership_count"] == 1
    assert handoff["default_tenant_id"] == created["tenant"]["id"]
    assert handoff["requires_selection"] is False
    assert handoff["no_workspace"] is False

    context = client.get("/auth/tenant-context", headers=_headers(token))
    assert context.status_code == 200, context.text
    assert context.json()["tenant_id"] == created["tenant"]["id"]


def test_existing_workspace_user_can_create_another_workspace_without_mutating_existing_membership(
    client: TestClient,
) -> None:
    user = _create_user(client)
    token = _login(client, email=user["email"])
    first = _create_workspace(
        client,
        token=token,
        name=_unique_workspace_name("First Company"),
    )
    second = _create_workspace(
        client,
        token=token,
        name=_unique_workspace_name("Second Company"),
    )

    memberships = client.get("/auth/tenant-memberships", headers=_headers(token))
    assert memberships.status_code == 200
    handoff = memberships.json()
    tenant_ids = {membership["tenant_id"] for membership in handoff["memberships"]}
    assert tenant_ids == {first["tenant"]["id"], second["tenant"]["id"]}
    assert handoff["requires_selection"] is True
    assert handoff["default_tenant_id"] is None

    ambiguous_context = client.get("/auth/tenant-context", headers=_headers(token))
    assert ambiguous_context.status_code == 409

    explicit_context = client.get(
        "/auth/tenant-context",
        headers=_headers(token, tenant_id=second["tenant"]["id"]),
    )
    assert explicit_context.status_code == 200
    assert explicit_context.json()["tenant_id"] == second["tenant"]["id"]


def test_slug_collisions_are_resolved_without_manual_ids(
    client: TestClient,
) -> None:
    first_user = _create_user(client)
    second_user = _create_user(client)
    first_token = _login(client, email=first_user["email"])
    second_token = _login(client, email=second_user["email"])
    collision_name = _unique_workspace_name("Collision Co")
    expected_slug = collision_name.lower().replace(" ", "-")

    first = _create_workspace(client, token=first_token, name=collision_name)
    second = _create_workspace(client, token=second_token, name=collision_name)

    assert first["tenant"]["slug"] == expected_slug
    assert second["tenant"]["slug"] == f"{expected_slug}-2"


def test_workspace_create_rejects_privilege_injection_and_requires_authentication(
    anonymous_client: TestClient,
) -> None:
    unauthenticated = anonymous_client.post(
        "/workspaces",
        json={"name": "No Auth Company"},
    )
    assert unauthenticated.status_code == 401

    user = _create_user(anonymous_client)
    token = _login(anonymous_client, email=user["email"])
    injected = anonymous_client.post(
        "/workspaces",
        headers=_headers(token),
        json={
            "name": "Injected Company",
            "tenant_id": str(uuid4()),
            "administrator_user_id": str(uuid4()),
            "owner_user_id": str(uuid4()),
            "role": "administrator",
            "membership_role": "administrator",
            "platform_access": True,
            "platform_access_role": "platform_admin",
            "platform_admin": True,
        },
    )
    assert injected.status_code == 422


def test_onboarding_is_tenant_scoped_and_derived_from_workspace_state(
    client: TestClient,
) -> None:
    owner = _create_user(client)
    owner_token = _login(client, email=owner["email"])
    created = _create_workspace(
        client,
        token=owner_token,
        name=_unique_workspace_name("Onboarding Co"),
    )
    tenant_id = created["tenant"]["id"]

    onboarding = client.get(
        "/onboarding",
        headers=_headers(owner_token, tenant_id=tenant_id),
    )
    assert onboarding.status_code == 200, onboarding.text
    payload = onboarding.json()
    steps = {step["key"]: step for step in payload["steps"]}
    assert steps["company"]["complete"] is False
    assert steps["channel"]["complete"] is False
    assert steps["knowledge"]["complete"] is False
    assert steps["ai_agent"]["complete"] is False
    assert steps["handoff"]["complete"] is False
    assert steps["team"]["complete"] is False
    assert steps["test"]["complete"] is False
    assert payload["completed_steps"] == 0
    assert payload["total_steps"] == 7
    assert payload["complete"] is False
    assert payload["subscription"]["plan"] == "business"

    stranger = _create_user(client)
    stranger_token = _login(client, email=stranger["email"])
    denied = client.get(
        "/onboarding",
        headers=_headers(stranger_token, tenant_id=tenant_id),
    )
    assert denied.status_code == 403


def test_company_profile_accepts_and_persists_canonical_domain(
    client: TestClient,
) -> None:
    user = _create_user(client)
    token = _login(client, email=user["email"])
    created = _create_workspace(
        client,
        token=token,
        name=_unique_workspace_name("Domain Co"),
    )
    tenant_id = created["tenant"]["id"]

    response = client.put(
        "/onboarding/company",
        headers=_headers(token, tenant_id=tenant_id),
        json={
            "website": "example.com",
            "industry": "Retail",
            "timezone": "UTC",
            "primary_language": "English",
        },
    )

    assert response.status_code == 200, response.text
    company = response.json()["company"]
    assert company["website"] == "https://example.com"
    assert company["company_domain"] == "example.com"
    assert company["domain_verification_status"] == "unverified"
    assert company["domain_verified_at"] is None

    profile = client.portal.call(
        _company_profile_for_tenant,
        tenant_id=tenant_id,
    )
    assert profile is not None
    assert profile.company_domain == "example.com"


def test_company_profile_rejects_invalid_company_url(
    client: TestClient,
) -> None:
    user = _create_user(client)
    token = _login(client, email=user["email"])
    created = _create_workspace(
        client,
        token=token,
        name=_unique_workspace_name("Invalid Domain Co"),
    )
    tenant_id = created["tenant"]["id"]

    response = client.put(
        "/onboarding/company",
        headers=_headers(token, tenant_id=tenant_id),
        json={
            "website": "http://localhost:8000",
            "industry": "Retail",
            "timezone": "UTC",
            "primary_language": "English",
        },
    )

    assert response.status_code == 422


def test_subscription_and_entitlements_are_tenant_scoped(
    client: TestClient,
) -> None:
    user = _create_user(client)
    token = _login(client, email=user["email"])
    first = _create_workspace(
        client,
        token=token,
        name=_unique_workspace_name("Entitlement One"),
    )
    second = _create_workspace(
        client,
        token=token,
        name=_unique_workspace_name("Entitlement Two"),
    )

    first_subscription = client.get(
        "/subscription",
        headers=_headers(token, tenant_id=first["tenant"]["id"]),
    )
    second_entitlements = client.get(
        "/entitlements",
        headers=_headers(token, tenant_id=second["tenant"]["id"]),
    )

    assert first_subscription.status_code == 200
    assert first_subscription.json()["tenant_id"] == first["tenant"]["id"]
    assert first_subscription.json()["plan"] == "business"
    assert first_subscription.json()["status"] == "trialing"
    assert first_subscription.json()["trial_days_remaining"] == 14
    assert second_entitlements.status_code == 200
    assert second_entitlements.json()["plan"] == "business"
    assert second_entitlements.json()["entitlements"]["advanced_routing"] is True
    assert second_entitlements.json()["limits"]["human_agents"] == 10


def test_workspace_ai_shutdown_is_administrator_only(
    client: TestClient,
) -> None:
    owner = _create_user(client)
    owner_token = _login(client, email=owner["email"])
    created = _create_workspace(
        client,
        token=owner_token,
        name=_unique_workspace_name("AI Shutdown"),
    )
    tenant_id = created["tenant"]["id"]

    support_agent = _create_user(client)
    support_agent_token = _login(client, email=support_agent["email"])
    client.portal.call(
        _add_tenant_membership,
        tenant_id=tenant_id,
        user_id=support_agent["id"],
        role=TenantMembershipRole.SUPPORT_AGENT,
    )

    denied = client.patch(
        "/workspace/ai-configuration",
        headers=_headers(support_agent_token, tenant_id=tenant_id),
        json={"ai_enabled": False},
    )
    assert denied.status_code == 403

    updated = client.patch(
        "/workspace/ai-configuration",
        headers=_headers(owner_token, tenant_id=tenant_id),
        json={"ai_enabled": False},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["ai_enabled"] is False
    assert updated.json()["effective_ai_mode"] == "human_only"
    assert updated.json()["blocking_reason"] == "workspace_ai_disabled"


def test_queue_ai_shutdown_and_workspace_override(
    client: TestClient,
) -> None:
    owner = _create_user(client)
    token = _login(client, email=owner["email"])
    created = _create_workspace(
        client,
        token=token,
        name=_unique_workspace_name("Queue AI Shutdown"),
    )
    tenant_id = created["tenant"]["id"]

    queues = client.get(
        "/assignments/queues",
        headers=_headers(token, tenant_id=tenant_id),
    )
    assert queues.status_code == 200
    queue = queues.json()[0]
    assert queue["ai_handling_mode"] == "ai_allowed"

    queue_update = client.patch(
        f"/assignments/queues/{queue['id']}",
        headers=_headers(token, tenant_id=tenant_id),
        json={"ai_handling_mode": "human_only"},
    )
    assert queue_update.status_code == 200, queue_update.text
    assert queue_update.json()["ai_handling_mode"] == "human_only"

    client.patch(
        "/workspace/ai-configuration",
        headers=_headers(token, tenant_id=tenant_id),
        json={"ai_enabled": False},
    )

    reset_queue = client.patch(
        f"/assignments/queues/{queue['id']}",
        headers=_headers(token, tenant_id=tenant_id),
        json={"ai_handling_mode": "ai_allowed"},
    )
    assert reset_queue.status_code == 200
    assert reset_queue.json()["ai_handling_mode"] == "ai_allowed"

    workspace_ai = client.get(
        "/workspace/ai-configuration",
        headers=_headers(token, tenant_id=tenant_id),
    )
    assert workspace_ai.status_code == 200
    assert workspace_ai.json()["effective_ai_mode"] == "human_only"


def test_queue_ai_shutdown_is_administrator_only(
    client: TestClient,
) -> None:
    owner = _create_user(client)
    owner_token = _login(client, email=owner["email"])
    created = _create_workspace(
        client,
        token=owner_token,
        name=_unique_workspace_name("Queue Admin Only"),
    )
    tenant_id = created["tenant"]["id"]

    supervisor = _create_user(client)
    supervisor_token = _login(client, email=supervisor["email"])
    client.portal.call(
        _add_tenant_membership,
        tenant_id=tenant_id,
        user_id=supervisor["id"],
        role=TenantMembershipRole.SUPERVISOR,
    )

    queues = client.get(
        "/assignments/queues",
        headers=_headers(owner_token, tenant_id=tenant_id),
    )
    assert queues.status_code == 200
    queue_id = queues.json()[0]["id"]

    denied = client.patch(
        f"/assignments/queues/{queue_id}",
        headers=_headers(supervisor_token, tenant_id=tenant_id),
        json={"ai_handling_mode": "human_only"},
    )
    assert denied.status_code == 403

    ordinary_queue_edit = client.patch(
        f"/assignments/queues/{queue_id}",
        headers=_headers(supervisor_token, tenant_id=tenant_id),
        json={"description": "Supervisor can still manage normal queue fields."},
    )
    assert ordinary_queue_edit.status_code == 200


def test_queue_ai_configuration_preserves_tenant_isolation(
    client: TestClient,
) -> None:
    owner = _create_user(client)
    token = _login(client, email=owner["email"])
    first = _create_workspace(
        client,
        token=token,
        name=_unique_workspace_name("Tenant One AI"),
    )
    second = _create_workspace(
        client,
        token=token,
        name=_unique_workspace_name("Tenant Two AI"),
    )

    first_queues = client.get(
        "/assignments/queues",
        headers=_headers(token, tenant_id=first["tenant"]["id"]),
    )
    second_queues = client.get(
        "/assignments/queues",
        headers=_headers(token, tenant_id=second["tenant"]["id"]),
    )
    assert first_queues.status_code == 200
    assert second_queues.status_code == 200
    second_queue_id = second_queues.json()[0]["id"]

    cross_tenant = client.patch(
        f"/assignments/queues/{second_queue_id}",
        headers=_headers(token, tenant_id=first["tenant"]["id"]),
        json={"ai_handling_mode": "human_only"},
    )

    assert cross_tenant.status_code == 404


def test_support_channel_web_chat_lifecycle_and_list_contract(
    client: TestClient,
) -> None:
    user = _create_user(client)
    token = _login(client, email=user["email"])
    created = _create_workspace(
        client,
        token=token,
        name=_unique_workspace_name("Channels Co"),
    )
    tenant_id = created["tenant"]["id"]

    initial = client.get("/channels", headers=_headers(token, tenant_id=tenant_id))
    assert initial.status_code == 200
    assert initial.json() == []

    created_channel = client.post(
        "/channels",
        headers=_headers(token, tenant_id=tenant_id),
        json={
            "type": "web_chat",
            "name": "Web chat",
            "is_primary": True,
        },
    )
    assert created_channel.status_code == 201, created_channel.text
    channel = created_channel.json()
    assert channel["type"] == "web_chat"
    assert channel["status"] == "pending"
    assert channel["is_primary"] is True
    assert channel["is_enabled"] is True
    assert channel["health"] == "unknown"
    assert channel["ai_eligible"] is False
    assert channel["ai_block_reason"] == "channel_not_connected"
    assert channel["entitlement_available"] is True
    assert channel["public_identifier"].startswith("ch_")

    connected = client.post(
        f"/channels/{channel['id']}/connect",
        headers=_headers(token, tenant_id=tenant_id),
    )
    assert connected.status_code == 200, connected.text
    assert connected.json()["channel"]["status"] == "connected"
    assert connected.json()["channel"]["connected_at"] is not None
    assert connected.json()["channel"]["ai_eligible"] is True

    listed = client.get("/channels", headers=_headers(token, tenant_id=tenant_id))
    assert listed.status_code == 200
    assert listed.json()[0]["id"] == channel["id"]
    assert listed.json()[0]["status"] == "connected"

    disconnected = client.post(
        f"/channels/{channel['id']}/disconnect",
        headers=_headers(token, tenant_id=tenant_id),
    )
    assert disconnected.status_code == 200
    assert disconnected.json()["channel"]["status"] == "disconnected"
    assert disconnected.json()["channel"]["ai_block_reason"] == "channel_not_connected"


def test_email_channel_remains_pending_without_provider_validation(
    client: TestClient,
) -> None:
    user = _create_user(client)
    token = _login(client, email=user["email"])
    created = _create_workspace(
        client,
        token=token,
        name=_unique_workspace_name("Email Channel Co"),
    )
    tenant_id = created["tenant"]["id"]

    channel_response = client.post(
        "/channels",
        headers=_headers(token, tenant_id=tenant_id),
        json={
            "type": "email",
            "name": "Support email",
            "external_account_name": "support@example.com",
            "configuration": {"inbound_address": "support@example.com"},
        },
    )
    assert channel_response.status_code == 201, channel_response.text
    connect = client.post(
        f"/channels/{channel_response.json()['id']}/connect",
        headers=_headers(token, tenant_id=tenant_id),
    )
    assert connect.status_code == 200
    assert connect.json()["channel"]["status"] == "pending"
    assert connect.json()["channel"]["last_error"] == "email_provider_not_configured"


def test_support_channel_admin_only_mutation_and_tenant_isolation(
    client: TestClient,
) -> None:
    owner = _create_user(client)
    owner_token = _login(client, email=owner["email"])
    first = _create_workspace(
        client,
        token=owner_token,
        name=_unique_workspace_name("Channel Tenant One"),
    )
    second = _create_workspace(
        client,
        token=owner_token,
        name=_unique_workspace_name("Channel Tenant Two"),
    )

    support_agent = _create_user(client)
    support_agent_token = _login(client, email=support_agent["email"])
    client.portal.call(
        _add_tenant_membership,
        tenant_id=first["tenant"]["id"],
        user_id=support_agent["id"],
        role=TenantMembershipRole.SUPPORT_AGENT,
    )

    denied_create = client.post(
        "/channels",
        headers=_headers(support_agent_token, tenant_id=first["tenant"]["id"]),
        json={"type": "web_chat", "name": "Agent channel"},
    )
    assert denied_create.status_code == 403

    second_channel = client.post(
        "/channels",
        headers=_headers(owner_token, tenant_id=second["tenant"]["id"]),
        json={"type": "web_chat", "name": "Second tenant chat"},
    )
    assert second_channel.status_code == 201

    cross_tenant = client.get(
        f"/channels/{second_channel.json()['id']}",
        headers=_headers(owner_token, tenant_id=first["tenant"]["id"]),
    )
    assert cross_tenant.status_code == 404


def test_support_channel_entitlements_allow_initial_channels_and_reject_future_starter_channel(
    client: TestClient,
) -> None:
    user = _create_user(client)
    token = _login(client, email=user["email"])
    created = _create_workspace(
        client,
        token=token,
        name=_unique_workspace_name("Channel Entitlements"),
    )
    tenant_id = created["tenant"]["id"]

    client.portal.call(
        _set_subscription_plan,
        tenant_id=tenant_id,
        plan=SubscriptionPlan.STARTER,
    )

    web_chat = client.post(
        "/channels",
        headers=_headers(token, tenant_id=tenant_id),
        json={"type": "web_chat", "name": "Starter chat"},
    )
    email = client.post(
        "/channels",
        headers=_headers(token, tenant_id=tenant_id),
        json={"type": "email", "name": "Starter email"},
    )
    whatsapp = client.post(
        "/channels",
        headers=_headers(token, tenant_id=tenant_id),
        json={"type": "whatsapp", "name": "Future WhatsApp"},
    )

    assert web_chat.status_code == 201, web_chat.text
    assert email.status_code == 201, email.text
    assert whatsapp.status_code == 422


def test_onboarding_channel_readiness_tracks_connected_enabled_channel(
    client: TestClient,
) -> None:
    user = _create_user(client)
    token = _login(client, email=user["email"])
    created = _create_workspace(
        client,
        token=token,
        name=_unique_workspace_name("Onboarding Channels"),
    )
    tenant_id = created["tenant"]["id"]

    company = client.put(
        "/onboarding/company",
        headers=_headers(token, tenant_id=tenant_id),
        json={
            "website": "example.com",
            "industry": "Retail",
            "timezone": "UTC",
            "primary_language": "English",
        },
    )
    assert company.status_code == 200

    before = client.get("/onboarding", headers=_headers(token, tenant_id=tenant_id))
    assert before.status_code == 200
    before_steps = {step["key"]: step for step in before.json()["steps"]}
    assert before_steps["company"]["complete"] is True
    assert before_steps["channel"]["complete"] is False
    assert before.json()["readiness_score"] == 17

    channel = client.post(
        "/channels",
        headers=_headers(token, tenant_id=tenant_id),
        json={"type": "web_chat", "name": "Primary chat", "is_primary": True},
    )
    assert channel.status_code == 201
    connected = client.post(
        f"/channels/{channel.json()['id']}/connect",
        headers=_headers(token, tenant_id=tenant_id),
    )
    assert connected.status_code == 200

    after = client.get("/onboarding", headers=_headers(token, tenant_id=tenant_id))
    assert after.status_code == 200
    after_steps = {step["key"]: step for step in after.json()["steps"]}
    assert after_steps["company"]["complete"] is True
    assert after_steps["channel"]["complete"] is True
    assert after_steps["knowledge"]["status"] == "current"
    assert after.json()["readiness_score"] == 33

    disabled = client.patch(
        f"/channels/{channel.json()['id']}",
        headers=_headers(token, tenant_id=tenant_id),
        json={"is_enabled": False},
    )
    assert disabled.status_code == 200
    disabled_onboarding = client.get(
        "/onboarding",
        headers=_headers(token, tenant_id=tenant_id),
    )
    assert disabled_onboarding.status_code == 200
    disabled_steps = {
        step["key"]: step for step in disabled_onboarding.json()["steps"]
    }
    assert disabled_steps["channel"]["complete"] is False


def test_onboarding_knowledge_readiness_tracks_active_usable_knowledge(
    client: TestClient,
) -> None:
    user = _create_user(client)
    token = _login(client, email=user["email"])
    created = _create_workspace(
        client,
        token=token,
        name=_unique_workspace_name("Onboarding Knowledge"),
    )
    tenant_id = created["tenant"]["id"]
    headers = _headers(token, tenant_id=tenant_id)

    company = client.put(
        "/onboarding/company",
        headers=headers,
        json={
            "website": "example.com",
            "industry": "Retail",
            "timezone": "UTC",
            "primary_language": "English",
        },
    )
    assert company.status_code == 200

    channel = client.post(
        "/channels",
        headers=headers,
        json={"type": "web_chat", "name": "Knowledge chat"},
    )
    assert channel.status_code == 201
    connected = client.post(
        f"/channels/{channel.json()['id']}/connect",
        headers=headers,
    )
    assert connected.status_code == 200

    before = client.get(
        "/onboarding",
        headers=headers,
    )
    assert before.status_code == 200
    before_steps = {step["key"]: step for step in before.json()["steps"]}
    assert before_steps["knowledge"]["complete"] is False
    assert before_steps["knowledge"]["status"] == "current"
    assert before.json()["readiness_score"] == 33

    created_document = client.post(
        "/knowledge/documents",
        headers=headers,
        json=_knowledge_payload(
            slug=f"onboarding-knowledge-{uuid4().hex[:8]}",
        ),
    )
    assert created_document.status_code == 201, created_document.text

    draft_onboarding = client.get(
        "/onboarding",
        headers=headers,
    )
    assert draft_onboarding.status_code == 200
    draft_steps = {
        step["key"]: step for step in draft_onboarding.json()["steps"]
    }
    assert draft_steps["knowledge"]["complete"] is False
    assert draft_onboarding.json()["readiness_score"] == 33

    ingested = client.post(
        f"/knowledge/documents/{created_document.json()['id']}/ingest",
        headers=headers,
    )
    assert ingested.status_code == 200

    inactive_with_chunks = client.get(
        "/onboarding",
        headers=headers,
    )
    assert inactive_with_chunks.status_code == 200
    inactive_steps = {
        step["key"]: step
        for step in inactive_with_chunks.json()["steps"]
    }
    assert inactive_steps["knowledge"]["complete"] is False
    assert inactive_with_chunks.json()["readiness_score"] == 33

    activated = client.post(
        f"/knowledge/documents/{created_document.json()['id']}/activate",
        headers=headers,
    )
    assert activated.status_code == 200

    readiness = client.get(
        "/knowledge/readiness",
        headers=headers,
    )
    assert readiness.status_code == 200
    assert readiness.json()["ready"] is True

    after = client.get(
        "/onboarding",
        headers=headers,
    )
    assert after.status_code == 200
    after_steps = {step["key"]: step for step in after.json()["steps"]}
    assert after_steps["knowledge"]["complete"] is True
    assert after_steps["ai_agent"]["status"] == "current"
    assert after.json()["readiness_score"] == 50


def test_channel_ai_eligibility_respects_workspace_and_queue_shutdown(
    client: TestClient,
) -> None:
    user = _create_user(client)
    token = _login(client, email=user["email"])
    created = _create_workspace(
        client,
        token=token,
        name=_unique_workspace_name("Channel AI"),
    )
    tenant_id = created["tenant"]["id"]
    channel = client.post(
        "/channels",
        headers=_headers(token, tenant_id=tenant_id),
        json={"type": "web_chat", "name": "AI chat"},
    )
    assert channel.status_code == 201
    connected = client.post(
        f"/channels/{channel.json()['id']}/connect",
        headers=_headers(token, tenant_id=tenant_id),
    )
    assert connected.status_code == 200
    assert connected.json()["channel"]["ai_eligible"] is True

    disabled_workspace = client.patch(
        "/workspace/ai-configuration",
        headers=_headers(token, tenant_id=tenant_id),
        json={"ai_enabled": False},
    )
    assert disabled_workspace.status_code == 200
    workspace_blocked = client.get(
        f"/channels/{channel.json()['id']}",
        headers=_headers(token, tenant_id=tenant_id),
    )
    assert workspace_blocked.status_code == 200
    assert workspace_blocked.json()["ai_eligible"] is False
    assert workspace_blocked.json()["ai_block_reason"] == "workspace_ai_disabled"


def test_support_request_paths_still_work_and_attach_connected_channel_when_available(
    client: TestClient,
) -> None:
    user = _create_user(client)
    token = _login(client, email=user["email"])
    created = _create_workspace(
        client,
        token=token,
        name=_unique_workspace_name("Support Intake Channel"),
        slug=f"support-intake-{uuid4().hex[:8]}",
    )
    tenant_id = created["tenant"]["id"]
    slug = created["tenant"]["slug"]

    no_channel_request = client.post(
        f"/support/workspaces/{slug}/requests",
        json={
            "customer_email": f"intake-{uuid4()}@example.com",
            "customer_name": "Intake Customer",
            "subject": "Need help",
            "message": "I need help with my order.",
            "channel": "web",
            "client_request_id": f"intake-{uuid4().hex}",
        },
    )
    assert no_channel_request.status_code == 201, no_channel_request.text
    assert (
        client.portal.call(
            _conversation_support_channel_id,
            conversation_id=no_channel_request.json()["conversation_id"],
        )
        is None
    )

    channel = client.post(
        "/channels",
        headers=_headers(token, tenant_id=tenant_id),
        json={"type": "web_chat", "name": "Intake chat", "is_primary": True},
    )
    assert channel.status_code == 201
    connected = client.post(
        f"/channels/{channel.json()['id']}/connect",
        headers=_headers(token, tenant_id=tenant_id),
    )
    assert connected.status_code == 200

    mapped_request = client.post(
        f"/support/workspaces/{slug}/requests",
        json={
            "customer_email": f"mapped-{uuid4()}@example.com",
            "customer_name": "Mapped Customer",
            "subject": "Need more help",
            "message": "I need help through the widget.",
            "channel": "web",
            "client_request_id": f"mapped-{uuid4().hex}",
        },
    )
    assert mapped_request.status_code == 201, mapped_request.text
    assert client.portal.call(
        _conversation_support_channel_id,
        conversation_id=mapped_request.json()["conversation_id"],
    ) == channel.json()["id"]
