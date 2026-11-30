from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi.testclient import TestClient

from app.core.database import AsyncSessionLocal
from app.models.simulation_run import SimulationRun
from app.models.support_channel import (
    SupportChannel,
    SupportChannelStatus,
    SupportChannelType,
)
from app.models.support_queue import QueueAIHandlingMode, SupportQueue
from app.models.tenant import Tenant, TenantMembership, TenantMembershipRole
from app.services.ai_configuration import AIConfigurationService
from app.services.support_runtime import SupportRuntimeDecisionService


PASSWORD = "StrongPassword123!"


def _create_user(
    client: TestClient,
    *,
    role: str = "customer",
) -> dict[str, str]:
    response = client.post(
        "/users",
        json={
            "email": f"ai-control-{uuid4()}@example.com",
            "password": PASSWORD,
            "full_name": "AI Control User",
            "role": role,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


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
    name: str = "AI Control Workspace",
) -> dict[str, object]:
    response = client.post(
        "/workspaces",
        headers=_headers(token),
        json={"name": f"{name} {uuid4().hex[:8]}"},
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _add_membership(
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


def _workspace_with_admin(client: TestClient) -> tuple[str, str]:
    owner = _create_user(client)
    token = _login(client, email=owner["email"])
    created = _create_workspace(client, token=token)
    return token, created["tenant"]["id"]


def _complete_company_channel_knowledge(
    client: TestClient,
    *,
    token: str,
    tenant_id: str,
) -> None:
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
    assert company.status_code == 200, company.text

    channel = client.post(
        "/channels",
        headers=headers,
        json={"type": "web_chat", "name": "AI Control Chat"},
    )
    assert channel.status_code == 201, channel.text
    connected = client.post(
        f"/channels/{channel.json()['id']}/connect",
        headers=headers,
    )
    assert connected.status_code == 200, connected.text

    document = client.post(
        "/knowledge/documents",
        headers=headers,
        json={
            "title": "AI Control FAQ",
            "slug": f"ai-control-faq-{uuid4().hex[:8]}",
            "description": "Knowledge for onboarding.",
            "document_type": "faq",
            "source_name": "Test",
            "mime_type": "text/plain",
            "original_content": (
                "AI control onboarding knowledge.\n\n"
                "Customers can ask about tracking, refunds, and "
                "handoff behavior."
            ),
            "language": "en",
            "tags": ["ai", "control"],
            "document_metadata": {},
        },
    )
    assert document.status_code == 201, document.text
    ingested = client.post(
        f"/knowledge/documents/{document.json()['id']}/ingest",
        headers=headers,
    )
    assert ingested.status_code == 200, ingested.text
    activated = client.post(
        f"/knowledge/documents/{document.json()['id']}/activate",
        headers=headers,
    )
    assert activated.status_code == 200, activated.text


def _configure_ai_agent(
    client: TestClient,
    *,
    token: str,
    tenant_id: str,
) -> None:
    response = client.patch(
        "/ai/configuration",
        headers=_headers(token, tenant_id=tenant_id),
        json={
            "display_name": "Runtime AI",
            "enabled_for_new_conversations": True,
            "default_autonomy_level": "approval_gated",
            "tone": "professional",
            "primary_language": "English",
            "response_style": "concise",
            "require_citations_when_available": True,
            "max_tool_iterations": 5,
            "max_runtime_seconds": 60,
            "allow_proactive_messages": False,
        },
    )
    assert response.status_code == 200, response.text


def _configure_handoff(
    client: TestClient,
    *,
    token: str,
    tenant_id: str,
    queue_id: str,
) -> None:
    response = client.patch(
        "/handoff-policy",
        headers=_headers(token, tenant_id=tenant_id),
        json={
            "enabled": True,
            "handoff_on_customer_request": True,
            "handoff_on_tool_failure": True,
            "handoff_on_ai_error": True,
            "handoff_on_approval_required": True,
            "low_confidence_threshold": 0.65,
            "default_queue_id": queue_id,
        },
    )
    assert response.status_code == 200, response.text


async def _create_simulation_run(
    *,
    tenant_id: str,
    status_value: str,
) -> None:
    now = datetime.now(UTC)
    async with AsyncSessionLocal() as session:
        session.add(
            SimulationRun(
                name=f"Readiness {status_value} {uuid4().hex[:8]}",
                tenant_id=UUID(tenant_id),
                seed=2026,
                status=status_value,
                scenario_count=3,
                started_at=now,
                completed_at=(
                    now
                    if status_value == "passed"
                    else None
                ),
                failed_at=(
                    now
                    if status_value == "failed"
                    else None
                ),
                configuration={},
                summary={"status": status_value},
            )
        )
        await session.commit()


def test_ai_settings_defaults_do_not_complete_onboarding_and_update_does(
    client: TestClient,
) -> None:
    token, tenant_id = _workspace_with_admin(client)
    headers = _headers(token, tenant_id=tenant_id)

    default_response = client.get("/ai/configuration", headers=headers)
    assert default_response.status_code == 200
    assert default_response.json()["ready"] is False
    assert default_response.json()["configured_at"] is None

    updated = client.patch(
        "/ai/configuration",
        headers=headers,
        json={
            "display_name": "SupGent Copilot",
            "enabled_for_new_conversations": True,
            "default_autonomy_level": "approval_gated",
            "tone": "professional",
            "primary_language": "English",
            "response_style": "concise",
            "require_citations_when_available": True,
            "max_tool_iterations": 6,
            "max_runtime_seconds": 90,
            "allow_proactive_messages": False,
        },
    )

    assert updated.status_code == 200, updated.text
    payload = updated.json()
    assert payload["ready"] is True
    assert payload["configured_at"] is not None
    assert payload["workspace_ai_enabled"] is True
    assert payload["effective_ai_mode"] == "ai_enabled"


def test_ai_configuration_mutation_is_admin_only(
    client: TestClient,
) -> None:
    admin_token, tenant_id = _workspace_with_admin(client)
    agent = _create_user(client)
    agent_token = _login(client, email=agent["email"])
    client.portal.call(
        _add_membership,
        tenant_id=tenant_id,
        user_id=agent["id"],
        role=TenantMembershipRole.SUPPORT_AGENT,
    )

    denied = client.patch(
        "/ai/configuration",
        headers=_headers(agent_token, tenant_id=tenant_id),
        json={
            "display_name": "Denied",
            "enabled_for_new_conversations": True,
            "default_autonomy_level": "draft",
            "tone": "professional",
            "primary_language": "English",
            "response_style": "concise",
            "require_citations_when_available": True,
            "max_tool_iterations": 5,
            "max_runtime_seconds": 60,
            "allow_proactive_messages": False,
        },
    )
    allowed_read = client.get(
        "/ai/configuration",
        headers=_headers(admin_token, tenant_id=tenant_id),
    )

    assert denied.status_code == 403
    assert allowed_read.status_code == 200


def test_ai_settings_are_tenant_scoped(
    client: TestClient,
) -> None:
    owner = _create_user(client)
    token = _login(client, email=owner["email"])
    first = _create_workspace(client, token=token, name="AI Tenant One")
    second = _create_workspace(client, token=token, name="AI Tenant Two")

    configured = client.patch(
        "/ai/configuration",
        headers=_headers(token, tenant_id=first["tenant"]["id"]),
        json={
            "display_name": "Tenant One AI",
            "enabled_for_new_conversations": True,
            "default_autonomy_level": "approval_gated",
            "tone": "warm",
            "primary_language": "English",
            "response_style": "detailed",
            "require_citations_when_available": True,
            "max_tool_iterations": 5,
            "max_runtime_seconds": 60,
            "allow_proactive_messages": False,
        },
    )
    second_read = client.get(
        "/ai/configuration",
        headers=_headers(token, tenant_id=second["tenant"]["id"]),
    )

    assert configured.status_code == 200
    assert configured.json()["ready"] is True
    assert second_read.status_code == 200
    assert second_read.json()["ready"] is False
    assert second_read.json()["display_name"] == "SupGent AI"


def test_action_policy_resolution_and_disabled_action(
    client: TestClient,
) -> None:
    token, tenant_id = _workspace_with_admin(client)
    headers = _headers(token, tenant_id=tenant_id)

    policy = client.patch(
        "/ai/action-policies/refund_recommendation",
        headers=headers,
        json={
            "autonomy_level": "approval_gated",
            "is_enabled": True,
            "approval_required": True,
            "approval_threshold": 0.75,
        },
    )
    disabled = client.patch(
        "/ai/action-policies/account_deletion",
        headers=headers,
        json={
            "autonomy_level": "suggest_only",
            "is_enabled": False,
            "approval_required": False,
        },
    )
    listed = client.get("/ai/action-policies", headers=headers)

    assert policy.status_code == 200, policy.text
    assert policy.json()["approval_required"] is True
    assert policy.json()["effective_autonomy_level"] == "approval_gated"
    assert disabled.status_code == 200, disabled.text
    assert disabled.json()["effective_enabled"] is False
    assert disabled.json()["reason"] == "action_disabled"
    assert listed.status_code == 200
    assert any(item["action_type"] == "faq" for item in listed.json())


def test_master_shutdown_and_queue_human_only_override_action_autonomy(
    client: TestClient,
) -> None:
    token, tenant_id = _workspace_with_admin(client)
    headers = _headers(token, tenant_id=tenant_id)

    queue = client.get("/assignments/queues", headers=headers).json()[0]
    queue_update = client.patch(
        f"/assignments/queues/{queue['id']}",
        headers=headers,
        json={"ai_handling_mode": "human_only"},
    )
    assert queue_update.status_code == 200, queue_update.text

    async def _resolve() -> tuple[str, str]:
        async with AsyncSessionLocal() as session:
            tenant = await session.get(Tenant, UUID(tenant_id))
            support_queue = await session.get(SupportQueue, UUID(queue["id"]))
            assert tenant is not None
            assert support_queue is not None
            queue_decision = await AIConfigurationService(
                session,
            ).resolve_action_autonomy(
                tenant=tenant,
                queue=support_queue,
                action_type="faq",
            )
            tenant.ai_enabled = False
            shutdown_decision = await AIConfigurationService(
                session,
            ).resolve_action_autonomy(
                tenant=tenant,
                action_type="faq",
            )
            return queue_decision.reason, shutdown_decision.reason

    queue_reason, shutdown_reason = client.portal.call(_resolve)

    assert queue_reason == "queue_human_only"
    assert shutdown_reason == "workspace_ai_disabled"


def test_handoff_policy_defaults_update_decisions_and_invalid_queue(
    client: TestClient,
) -> None:
    token, tenant_id = _workspace_with_admin(client)
    headers = _headers(token, tenant_id=tenant_id)
    queue = client.get("/assignments/queues", headers=headers).json()[0]

    default_response = client.get("/handoff-policy", headers=headers)
    assert default_response.status_code == 200
    assert default_response.json()["ready"] is False

    invalid_queue = client.patch(
        "/handoff-policy",
        headers=headers,
        json={
            "enabled": True,
            "default_queue_id": str(uuid4()),
        },
    )
    assert invalid_queue.status_code == 404

    configured = client.patch(
        "/handoff-policy",
        headers=headers,
        json={
            "enabled": True,
            "handoff_on_customer_request": True,
            "handoff_on_tool_failure": True,
            "handoff_on_ai_error": True,
            "handoff_on_approval_required": True,
            "low_confidence_threshold": 0.65,
            "default_queue_id": queue["id"],
            "notes": "Use general support first.",
        },
    )
    assert configured.status_code == 200, configured.text
    assert configured.json()["ready"] is True
    assert configured.json()["default_queue_name"] == queue["name"]

    async def _decisions():
        async with AsyncSessionLocal() as session:
            service = AIConfigurationService(session)
            customer = await service.resolve_handoff_policy(
                tenant_id=UUID(tenant_id),
                trigger="customer_requests_human",
            )
            approval = await service.resolve_handoff_policy(
                tenant_id=UUID(tenant_id),
                trigger="approval_required",
            )
            tool = await service.resolve_handoff_policy(
                tenant_id=UUID(tenant_id),
                trigger="tool_failure",
            )
            return customer, approval, tool

    customer, approval, tool = client.portal.call(_decisions)
    assert customer.required is True
    assert customer.reason == "customer_requests_human"
    assert approval.required is True
    assert approval.reason == "approval_required"
    assert tool.required is True
    assert tool.urgency == "high"


def test_onboarding_ai_agent_and_handoff_readiness_progression(
    client: TestClient,
) -> None:
    token, tenant_id = _workspace_with_admin(client)
    headers = _headers(token, tenant_id=tenant_id)
    _complete_company_channel_knowledge(
        client,
        token=token,
        tenant_id=tenant_id,
    )

    before = client.get("/onboarding", headers=headers)
    assert before.status_code == 200
    before_steps = {step["key"]: step for step in before.json()["steps"]}
    assert before_steps["ai_agent"]["status"] == "current"
    assert before_steps["ai_agent"]["complete"] is False
    assert before.json()["readiness_score"] == 50

    ai_config = client.patch(
        "/ai/configuration",
        headers=headers,
        json={
            "display_name": "Onboarding AI",
            "enabled_for_new_conversations": True,
            "default_autonomy_level": "approval_gated",
            "tone": "professional",
            "primary_language": "English",
            "response_style": "concise",
            "require_citations_when_available": True,
            "max_tool_iterations": 5,
            "max_runtime_seconds": 60,
            "allow_proactive_messages": False,
        },
    )
    assert ai_config.status_code == 200, ai_config.text

    after_ai = client.get("/onboarding", headers=headers)
    assert after_ai.status_code == 200
    ai_steps = {step["key"]: step for step in after_ai.json()["steps"]}
    assert ai_steps["ai_agent"]["complete"] is True
    assert ai_steps["handoff"]["status"] == "current"
    assert after_ai.json()["readiness_score"] == 67

    queue = client.get("/assignments/queues", headers=headers).json()[0]
    handoff = client.patch(
        "/handoff-policy",
        headers=headers,
        json={
            "enabled": True,
            "handoff_on_customer_request": True,
            "handoff_on_tool_failure": True,
            "handoff_on_ai_error": True,
            "handoff_on_approval_required": True,
            "low_confidence_threshold": 0.65,
            "default_queue_id": queue["id"],
        },
    )
    assert handoff.status_code == 200, handoff.text

    after_handoff = client.get("/onboarding", headers=headers)
    assert after_handoff.status_code == 200
    handoff_steps = {
        step["key"]: step for step in after_handoff.json()["steps"]
    }
    assert handoff_steps["handoff"]["complete"] is True
    assert handoff_steps["test"]["status"] == "current"
    assert after_handoff.json()["readiness_score"] == 83


def test_support_runtime_decision_matrix(
    client: TestClient,
) -> None:
    token, tenant_id = _workspace_with_admin(client)
    headers = _headers(token, tenant_id=tenant_id)
    queue = client.get("/assignments/queues", headers=headers).json()[0]

    async def _unconfigured_reason() -> str | None:
        async with AsyncSessionLocal() as session:
            tenant = await session.get(Tenant, UUID(tenant_id))
            assert tenant is not None
            decision = await SupportRuntimeDecisionService(
                session,
            ).decide(
                tenant=tenant,
                action_type="faq",
            )
            return decision.blocking_reason

    assert client.portal.call(_unconfigured_reason) == "ai_not_configured"

    _configure_ai_agent(
        client,
        token=token,
        tenant_id=tenant_id,
    )

    suggest_policy = client.patch(
        "/ai/action-policies/account_deletion",
        headers=headers,
        json={
            "autonomy_level": "suggest_only",
            "is_enabled": True,
            "approval_required": False,
        },
    )
    draft_policy = client.patch(
        "/ai/action-policies/draft_review",
        headers=headers,
        json={
            "autonomy_level": "draft",
            "is_enabled": True,
            "approval_required": False,
        },
    )
    autonomous_policy = client.patch(
        "/ai/action-policies/faq",
        headers=headers,
        json={
            "autonomy_level": "autonomous",
            "is_enabled": True,
            "approval_required": False,
        },
    )
    disabled_policy = client.patch(
        "/ai/action-policies/address_change",
        headers=headers,
        json={
            "autonomy_level": "approval_gated",
            "is_enabled": False,
            "approval_required": True,
        },
    )
    assert suggest_policy.status_code == 200, suggest_policy.text
    assert draft_policy.status_code == 200, draft_policy.text
    assert autonomous_policy.status_code == 200, autonomous_policy.text
    assert disabled_policy.status_code == 200, disabled_policy.text

    async def _matrix() -> dict[str, object]:
        async with AsyncSessionLocal() as session:
            tenant = await session.get(Tenant, UUID(tenant_id))
            support_queue = await session.get(SupportQueue, UUID(queue["id"]))
            assert tenant is not None
            assert support_queue is not None
            channel = SupportChannel(
                tenant_id=tenant.id,
                type=SupportChannelType.WEB_CHAT,
                name=f"Runtime disconnected {uuid4().hex[:8]}",
                status=SupportChannelStatus.DISCONNECTED,
                is_enabled=True,
            )
            session.add(channel)
            await session.flush()

            service = SupportRuntimeDecisionService(session)
            autonomous = await service.decide(
                tenant=tenant,
                action_type="faq",
            )
            draft = await service.decide(
                tenant=tenant,
                action_type="draft_review",
            )
            approval = await service.decide(
                tenant=tenant,
                action_type="refund_recommendation",
            )
            suggest = await service.decide(
                tenant=tenant,
                action_type="account_deletion",
            )
            disabled = await service.decide(
                tenant=tenant,
                action_type="address_change",
            )
            disconnected = await service.decide(
                tenant=tenant,
                action_type="faq",
                channel=channel,
            )

            support_queue.ai_handling_mode = QueueAIHandlingMode.HUMAN_ONLY
            queue_blocked = await service.decide(
                tenant=tenant,
                action_type="faq",
                queue=support_queue,
            )

            support_queue.ai_handling_mode = QueueAIHandlingMode.AI_ALLOWED
            tenant.ai_enabled = False
            shutdown = await service.decide(
                tenant=tenant,
                action_type="faq",
            )

            await session.rollback()

            return {
                "autonomous": autonomous.model_dump(mode="json"),
                "draft": draft.model_dump(mode="json"),
                "approval": approval.model_dump(mode="json"),
                "suggest": suggest.model_dump(mode="json"),
                "disabled": disabled.model_dump(mode="json"),
                "disconnected": disconnected.model_dump(mode="json"),
                "queue_blocked": queue_blocked.model_dump(mode="json"),
                "shutdown": shutdown.model_dump(mode="json"),
            }

    decisions = client.portal.call(_matrix)

    assert decisions["autonomous"]["ai_allowed"] is True
    assert decisions["autonomous"]["effective_mode"] == "autonomous"
    assert decisions["autonomous"]["requires_approval"] is False
    assert decisions["draft"]["effective_mode"] == "draft"
    assert decisions["draft"]["requires_approval"] is True
    assert decisions["approval"]["effective_mode"] == "approval_gated"
    assert decisions["approval"]["requires_approval"] is True
    assert decisions["suggest"]["effective_mode"] == "suggest_only"
    assert decisions["suggest"]["requires_approval"] is False
    assert decisions["disabled"]["blocking_reason"] == "action_disabled"
    assert decisions["disconnected"]["blocking_reason"] == "channel_not_connected"
    assert decisions["queue_blocked"]["blocking_reason"] == "queue_human_only"
    assert decisions["shutdown"]["blocking_reason"] == "workspace_ai_disabled"


def test_support_runtime_handoff_policy_and_tenant_isolation(
    client: TestClient,
) -> None:
    owner = _create_user(client)
    token = _login(client, email=owner["email"])
    first = _create_workspace(client, token=token, name="Runtime One")
    second = _create_workspace(client, token=token, name="Runtime Two")
    first_id = first["tenant"]["id"]
    second_id = second["tenant"]["id"]
    first_headers = _headers(token, tenant_id=first_id)
    first_queue = client.get(
        "/assignments/queues",
        headers=first_headers,
    ).json()[0]

    _configure_ai_agent(client, token=token, tenant_id=first_id)
    _configure_ai_agent(client, token=token, tenant_id=second_id)
    _configure_handoff(
        client,
        token=token,
        tenant_id=first_id,
        queue_id=first_queue["id"],
    )

    async def _decisions() -> tuple[dict[str, object], dict[str, object]]:
        async with AsyncSessionLocal() as session:
            first_tenant = await session.get(Tenant, UUID(first_id))
            second_tenant = await session.get(Tenant, UUID(second_id))
            assert first_tenant is not None
            assert second_tenant is not None
            service = SupportRuntimeDecisionService(session)
            first_decision = await service.decide(
                tenant=first_tenant,
                action_type="refund_recommendation",
            )
            second_decision = await service.decide(
                tenant=second_tenant,
                action_type="refund_recommendation",
            )
            return (
                first_decision.model_dump(mode="json"),
                second_decision.model_dump(mode="json"),
            )

    first_decision, second_decision = client.portal.call(_decisions)

    assert first_decision["ai_allowed"] is False
    assert first_decision["blocking_reason"] == "handoff_required"
    assert first_decision["handoff_reason"] == "approval_required"
    assert first_decision["target_queue_id"] == first_queue["id"]
    assert second_decision["ai_allowed"] is True
    assert second_decision["requires_approval"] is True
    assert second_decision["blocking_reason"] is None


def test_simulation_readiness_uses_successful_runs_and_tenant_scope(
    client: TestClient,
) -> None:
    owner = _create_user(client)
    token = _login(client, email=owner["email"])
    first = _create_workspace(client, token=token, name="Readiness One")
    second = _create_workspace(client, token=token, name="Readiness Two")
    first_id = first["tenant"]["id"]
    second_id = second["tenant"]["id"]

    empty = client.get(
        "/simulations/readiness",
        headers=_headers(token, tenant_id=first_id),
    )
    assert empty.status_code == 200, empty.text
    assert empty.json()["ready"] is False
    assert empty.json()["reason"] == "no_successful_simulation"

    client.portal.call(
        _create_simulation_run,
        tenant_id=first_id,
        status_value="failed",
    )
    failed = client.get(
        "/simulations/readiness",
        headers=_headers(token, tenant_id=first_id),
    )
    assert failed.status_code == 200, failed.text
    assert failed.json()["completed_runs"] == 1
    assert failed.json()["successful_runs"] == 0
    assert failed.json()["ready"] is False

    client.portal.call(
        _create_simulation_run,
        tenant_id=second_id,
        status_value="passed",
    )
    still_not_ready = client.get(
        "/simulations/readiness",
        headers=_headers(token, tenant_id=first_id),
    )
    assert still_not_ready.json()["ready"] is False

    client.portal.call(
        _create_simulation_run,
        tenant_id=first_id,
        status_value="passed",
    )
    ready = client.get(
        "/simulations/readiness",
        headers=_headers(token, tenant_id=first_id),
    )
    assert ready.status_code == 200, ready.text
    assert ready.json()["ready"] is True
    assert ready.json()["completed_runs"] == 2
    assert ready.json()["successful_runs"] == 1
    assert ready.json()["latest_success_at"] is not None
    assert ready.json()["reason"] is None


def test_onboarding_test_readiness_and_launch_flow(
    client: TestClient,
) -> None:
    admin_token, tenant_id = _workspace_with_admin(client)
    headers = _headers(admin_token, tenant_id=tenant_id)
    _complete_company_channel_knowledge(
        client,
        token=admin_token,
        tenant_id=tenant_id,
    )
    _configure_ai_agent(
        client,
        token=admin_token,
        tenant_id=tenant_id,
    )
    queue = client.get("/assignments/queues", headers=headers).json()[0]
    _configure_handoff(
        client,
        token=admin_token,
        tenant_id=tenant_id,
        queue_id=queue["id"],
    )

    before = client.get("/onboarding", headers=headers)
    assert before.status_code == 200, before.text
    before_steps = {step["key"]: step for step in before.json()["steps"]}
    assert before_steps["test"]["complete"] is False
    assert before.json()["readiness_score"] == 83
    assert before.json()["can_launch"] is False

    blocked_launch = client.post(
        "/onboarding/launch",
        headers=headers,
    )
    assert blocked_launch.status_code == 422

    client.portal.call(
        _create_simulation_run,
        tenant_id=tenant_id,
        status_value="passed",
    )

    ready = client.get("/onboarding", headers=headers)
    assert ready.status_code == 200, ready.text
    ready_payload = ready.json()
    ready_steps = {step["key"]: step for step in ready_payload["steps"]}
    assert ready_steps["test"]["complete"] is True
    assert ready_payload["readiness_score"] == 100
    assert ready_payload["can_launch"] is True
    assert ready_payload["status"] == "ready"

    agent = _create_user(client)
    agent_token = _login(client, email=agent["email"])
    client.portal.call(
        _add_membership,
        tenant_id=tenant_id,
        user_id=agent["id"],
        role=TenantMembershipRole.SUPPORT_AGENT,
    )
    denied = client.post(
        "/onboarding/launch",
        headers=_headers(agent_token, tenant_id=tenant_id),
    )
    assert denied.status_code == 403

    launched = client.post(
        "/onboarding/launch",
        headers=headers,
    )
    assert launched.status_code == 200, launched.text
    launched_payload = launched.json()
    assert launched_payload["launched"] is True
    assert launched_payload["status"] == "completed"
    assert launched_payload["launched_at"] is not None
    assert launched_payload["ai_enabled"] is True
    assert launched_payload["readiness_score"] == 100
    assert launched_payload["next_url"] == "/dashboard"

    repeated = client.post(
        "/onboarding/launch",
        headers=headers,
    )
    assert repeated.status_code == 200, repeated.text
    assert repeated.json()["launched_at"] == launched_payload["launched_at"]

    completed = client.get("/onboarding", headers=headers)
    assert completed.status_code == 200
    assert completed.json()["status"] == "completed"
    assert completed.json()["complete"] is True
