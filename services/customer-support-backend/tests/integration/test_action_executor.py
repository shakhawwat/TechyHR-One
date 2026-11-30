from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.core.exceptions import BusinessRuleError
from app.models.action_execution import ActionExecution, ActionExecutionStatus
from app.models.tenant import LEGACY_TENANT_ID
from app.schemas.agent import AgentProcessRequest
from app.schemas.tool_execution import ToolExecutionContext
from app.services.action_execution import ActionExecutionService
from app.services.action_executor import ActionExecutor
from app.services.agent_run import AgentRunService
from app.services.entitlements import EntitlementService


PASSWORD = "StrongPassword123!"


def create_user(
    client: TestClient,
    *,
    role: str,
) -> dict[str, object]:
    response = client.post(
        "/users",
        json={
            "email": f"tool-user-{uuid4()}@example.com",
            "password": PASSWORD,
            "full_name": "Tool Test User",
            "role": role,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def login_headers(
    client: TestClient,
    user: dict[str, object],
    *,
    tenant_id: str | None = None,
) -> dict[str, str]:
    response = client.post(
        "/auth/login",
        data={
            "username": user["email"],
            "password": PASSWORD,
        },
    )
    assert response.status_code == 200, response.text
    headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
    if tenant_id is not None:
        headers["X-Tenant-ID"] = tenant_id
    return headers


def configure_ai(client: TestClient) -> None:
    workspace_response = client.patch(
        "/workspace/ai-configuration",
        json={"ai_enabled": True},
    )
    assert workspace_response.status_code == 200, workspace_response.text
    response = client.patch(
        "/ai/configuration",
        json={
            "display_name": "SupGent AI",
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
    for action_type in ("faq", "order_tracking"):
        policy_response = client.patch(
            f"/ai/action-policies/{action_type}",
            json={
                "autonomy_level": "autonomous",
                "is_enabled": True,
                "approval_required": False,
            },
        )
        assert policy_response.status_code == 200, policy_response.text


def ensure_queue(client: TestClient) -> dict[str, object]:
    list_response = client.get("/assignments/queues")
    assert list_response.status_code == 200, list_response.text
    queues = list_response.json()
    if queues:
        return queues[0]

    response = client.post(
        "/assignments/queues",
        json={
            "name": "billing_support",
            "display_name": "Tool Execution Queue",
            "description": "Action executor integration test queue",
            "max_active_assignments_per_agent": 5,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def create_workspace_headers(
    client: TestClient,
) -> dict[str, str]:
    owner = create_user(client, role="administrator")
    headers = login_headers(client, owner)
    response = client.post(
        "/workspaces",
        headers=headers,
        json={"name": f"Tool Tenant {uuid4().hex[:8]}"},
    )
    assert response.status_code == 201, response.text
    return login_headers(
        client,
        owner,
        tenant_id=response.json()["tenant"]["id"],
    )


def create_support_context(client: TestClient) -> dict[str, object]:
    user = create_user(client, role="customer")
    customer_response = client.post(
        "/customers",
        json={
            "user_id": user["id"],
            "external_customer_id": f"EXT-{uuid4()}",
            "metadata_json": {},
        },
    )
    assert customer_response.status_code == 201, customer_response.text
    customer = customer_response.json()

    order_response = client.post(
        "/orders",
        json={
            "customer_id": customer["id"],
            "order_number": f"SO-{uuid4().hex[:12]}",
            "currency": "USD",
            "shipping_amount": "0.00",
            "tax_amount": "0.00",
            "items": [
                {
                    "product_name": "Tool Test Headphones",
                    "sku": f"SKU-{uuid4().hex[:8]}",
                    "quantity": 1,
                    "unit_price": "49.99",
                }
            ],
        },
    )
    assert order_response.status_code == 201, order_response.text
    order = order_response.json()

    ticket_response = client.post(
        "/tickets",
        json={
            "customer_id": customer["id"],
            "order_id": order["id"],
            "subject": "Tool test request",
            "category": "general",
            "priority": "normal",
        },
    )
    assert ticket_response.status_code == 201, ticket_response.text
    ticket = ticket_response.json()

    conversation_response = client.post(
        "/conversations",
        json={
            "ticket_id": ticket["id"],
            "channel": "web_chat",
        },
    )
    assert conversation_response.status_code == 201, conversation_response.text
    conversation = conversation_response.json()

    message_response = client.post(
        "/messages",
        headers=login_headers(client, user),
        json={
            "conversation_id": conversation["id"],
            "sender_type": "customer",
            "content": "Can you check my order?",
            "model_generated": False,
            "message_metadata": {},
        },
    )
    assert message_response.status_code == 201, message_response.text

    return {
        "user": user,
        "customer": customer,
        "order": order,
        "ticket": ticket,
        "conversation": conversation,
        "message": message_response.json(),
    }


async def create_agent_run(context: dict[str, object]):
    async with AsyncSessionLocal() as session:
        return await AgentRunService(session).create_run(
            ticket_id=UUID(context["ticket"]["id"]),
            payload=AgentProcessRequest(
                conversation_id=UUID(context["conversation"]["id"]),
                triggering_message_id=UUID(context["message"]["id"]),
                workflow_name="support_ticket_workflow",
                workflow_version="1.0.0",
            ),
            tenant_id=LEGACY_TENANT_ID,
        )


def execution_context(
    context: dict[str, object],
    *,
    agent_run_id=None,
    queue_id=None,
    autonomous: bool = True,
    idempotency_key: str | None = None,
) -> ToolExecutionContext:
    return ToolExecutionContext(
        tenant_id=LEGACY_TENANT_ID,
        user_id=UUID(context["user"]["id"]),
        conversation_id=UUID(context["conversation"]["id"]),
        ticket_id=UUID(context["ticket"]["id"]),
        customer_id=UUID(context["customer"]["id"]),
        agent_run_id=agent_run_id,
        queue_id=queue_id,
        autonomous=autonomous,
        idempotency_key=idempotency_key,
    )


def test_tool_catalog_api_is_staff_readable(client: TestClient) -> None:
    response = client.get("/ai/tools")

    assert response.status_code == 200, response.text
    names = {item["name"] for item in response.json()}
    assert "get_order" in names
    assert "request_handoff" in names
    assert all("input_model" not in item for item in response.json())


def test_read_tool_completes_and_records_trace(client: TestClient) -> None:
    configure_ai(client)
    context = create_support_context(client)
    agent_run = client.portal.call(create_agent_run, context)
    idempotency_key = f"get-order-once-{uuid4()}"

    async def execute():
        async with AsyncSessionLocal() as session:
            return await ActionExecutor(session).execute(
                tool_name="get_order",
                input={"order_id": context["order"]["id"]},
                context=execution_context(
                    context,
                    agent_run_id=agent_run.id,
                    idempotency_key=idempotency_key,
                ),
            )

    result = client.portal.call(execute)

    assert result.status == "completed"
    assert result.executed is True
    assert result.safe_summary == "Order looked up."
    assert result.agent_step_id is not None

    trace = client.get(f"/traces/agent-runs/{agent_run.id}")
    assert trace.status_code == 200, trace.text
    tool_events = [
        step
        for step in trace.json()["steps"]
        if step["title"] == "tool:get_order"
    ]
    assert tool_events
    assert "chain_of_thought" not in str(tool_events[0]["output_json"])


def test_tool_execution_persists_and_replays_by_idempotency_key(
    client: TestClient,
) -> None:
    configure_ai(client)
    context = create_support_context(client)
    agent_run = client.portal.call(create_agent_run, context)
    idempotency_key = f"persistent-get-order-{uuid4()}"

    async def execute_twice():
        async with AsyncSessionLocal() as session:
            executor = ActionExecutor(session)
            first = await executor.execute(
                tool_name="get_order",
                input={"order_id": context["order"]["id"]},
                context=execution_context(
                    context,
                    agent_run_id=agent_run.id,
                    idempotency_key=idempotency_key,
                ),
            )
            second = await executor.execute(
                tool_name="get_order",
                input={"order_id": context["order"]["id"]},
                context=execution_context(
                    context,
                    agent_run_id=agent_run.id,
                    idempotency_key=idempotency_key,
                ),
            )
            execution = (
                await session.execute(
                    select(ActionExecution).where(
                        ActionExecution.id == first.execution_id,
                    )
                )
            ).scalar_one()
            return first, second, execution

    first, second, execution = client.portal.call(execute_twice)

    assert first.status == "completed"
    assert first.execution_id is not None
    assert second.execution_id == first.execution_id
    assert second.agent_step_id == first.agent_step_id
    assert execution.status == ActionExecutionStatus.COMPLETED
    assert execution.attempt_count == 1
    assert execution.result_snapshot["safe_summary"] == "Order looked up."


def test_approval_gated_execution_resumes_after_approval(
    client: TestClient,
) -> None:
    configure_ai(client)
    context = create_support_context(client)
    agent_run = client.portal.call(create_agent_run, context)
    idempotency_key = f"draft-approval-resume-{uuid4()}"

    async def request_approval():
        async with AsyncSessionLocal() as session:
            return await ActionExecutor(session).execute(
                tool_name="create_response_draft",
                input={"draft_text": "We can help with that."},
                context=execution_context(
                    context,
                    agent_run_id=agent_run.id,
                    idempotency_key=idempotency_key,
                ),
            )

    waiting = client.portal.call(request_approval)

    assert waiting.status == "waiting_approval"
    assert waiting.execution_id is not None
    assert waiting.approval_request_id is not None

    approve = client.post(
        f"/ai/approvals/{waiting.approval_request_id}/approve",
        json={"reviewer_notes": "Approved."},
    )
    assert approve.status_code == 200, approve.text

    async def read_execution():
        async with AsyncSessionLocal() as session:
            execution = await ActionExecutionService(session).get(
                waiting.execution_id,
                tenant_id=LEGACY_TENANT_ID,
            )
            return ActionExecutionService(session).detail(execution)

    execution = client.portal.call(read_execution)

    assert execution.status == "completed"
    assert execution.approval_request_id == waiting.approval_request_id
    assert execution.approval_status == "approved"
    assert execution.attempt_count == 2
    assert execution.safe_summary == "Response draft validated."


def test_rejected_approval_cancels_waiting_execution(
    client: TestClient,
) -> None:
    configure_ai(client)
    context = create_support_context(client)
    agent_run = client.portal.call(create_agent_run, context)
    idempotency_key = f"draft-approval-reject-{uuid4()}"

    async def request_approval():
        async with AsyncSessionLocal() as session:
            return await ActionExecutor(session).execute(
                tool_name="create_response_draft",
                input={"draft_text": "Please review this."},
                context=execution_context(
                    context,
                    agent_run_id=agent_run.id,
                    idempotency_key=idempotency_key,
                ),
            )

    waiting = client.portal.call(request_approval)

    reject = client.post(
        f"/ai/approvals/{waiting.approval_request_id}/reject",
        json={"reviewer_notes": "Not safe."},
    )
    assert reject.status_code == 200, reject.text

    async def read_execution():
        async with AsyncSessionLocal() as session:
            execution = await ActionExecutionService(session).get(
                waiting.execution_id,
                tenant_id=LEGACY_TENANT_ID,
            )
            return ActionExecutionService(session).detail(execution)

    execution = client.portal.call(read_execution)

    assert execution.status == "cancelled"
    assert execution.approval_status == "rejected"
    assert execution.last_error_code == "approval_rejected"


def test_state_machine_rejects_terminal_resume(client: TestClient) -> None:
    configure_ai(client)
    context = create_support_context(client)

    async def execute_and_transition():
        async with AsyncSessionLocal() as session:
            result = await ActionExecutor(session).execute(
                tool_name="get_order",
                input={"order_id": context["order"]["id"]},
                context=execution_context(
                    context,
                    idempotency_key=f"terminal-transition-{uuid4()}",
                ),
            )
            execution = await ActionExecutionService(session).get(
                result.execution_id,
                tenant_id=LEGACY_TENANT_ID,
            )
            with pytest.raises(BusinessRuleError):
                await ActionExecutionService(session).transition(
                    execution,
                    ActionExecutionStatus.RUNNING,
                )

    client.portal.call(execute_and_transition)


def test_workspace_shutdown_blocks_approval_resume(
    client: TestClient,
) -> None:
    configure_ai(client)
    context = create_support_context(client)
    agent_run = client.portal.call(create_agent_run, context)

    async def request_approval():
        async with AsyncSessionLocal() as session:
            return await ActionExecutor(session).execute(
                tool_name="create_response_draft",
                input={"draft_text": "Please review this before sending."},
                context=execution_context(
                    context,
                    agent_run_id=agent_run.id,
                    idempotency_key=f"shutdown-before-resume-{uuid4()}",
                ),
            )

    waiting = client.portal.call(request_approval)
    disabled = client.patch(
        "/workspace/ai-configuration",
        json={"ai_enabled": False},
    )
    assert disabled.status_code == 200, disabled.text

    approve = client.post(
        f"/ai/approvals/{waiting.approval_request_id}/approve",
        json={"reviewer_notes": "Approved, but AI is now disabled."},
    )
    assert approve.status_code == 200, approve.text

    async def read_execution():
        async with AsyncSessionLocal() as session:
            execution = await ActionExecutionService(session).get(
                waiting.execution_id,
                tenant_id=LEGACY_TENANT_ID,
            )
            return ActionExecutionService(session).detail(execution)

    execution = client.portal.call(read_execution)

    assert execution.status == "blocked"
    assert execution.last_error_code == "policy_blocked"


def test_human_takeover_blocks_approval_resume(
    client: TestClient,
) -> None:
    configure_ai(client)
    context = create_support_context(client)
    agent_run = client.portal.call(create_agent_run, context)

    async def request_approval():
        async with AsyncSessionLocal() as session:
            return await ActionExecutor(session).execute(
                tool_name="create_response_draft",
                input={"draft_text": "Please review this before sending."},
                context=execution_context(
                    context,
                    agent_run_id=agent_run.id,
                    idempotency_key=f"takeover-before-resume-{uuid4()}",
                ),
            )

    waiting = client.portal.call(request_approval)
    takeover = client.post(
        f"/conversations/{context['conversation']['id']}/take-over",
    )
    assert takeover.status_code == 200, takeover.text

    approve = client.post(
        f"/ai/approvals/{waiting.approval_request_id}/approve",
        json={"reviewer_notes": "Approved after takeover."},
    )
    assert approve.status_code == 200, approve.text

    async def read_execution():
        async with AsyncSessionLocal() as session:
            execution = await ActionExecutionService(session).get(
                waiting.execution_id,
                tenant_id=LEGACY_TENANT_ID,
            )
            return ActionExecutionService(session).detail(execution)

    execution = client.portal.call(read_execution)

    assert execution.status == "blocked"
    assert execution.last_error_code == "permission_denied"


def test_action_execution_inspection_activity_and_operations_api(
    client: TestClient,
) -> None:
    configure_ai(client)
    context = create_support_context(client)
    idempotency_key = f"api-visible-execution-{uuid4()}"

    async def execute():
        async with AsyncSessionLocal() as session:
            return await ActionExecutor(session).execute(
                tool_name="get_order",
                input={"order_id": context["order"]["id"]},
                context=execution_context(
                    context,
                    idempotency_key=idempotency_key,
                ),
            )

    result = client.portal.call(execute)
    assert result.execution_id is not None

    listing = client.get("/ai/executions?tool_name=get_order")
    assert listing.status_code == 200, listing.text
    assert any(
        item["id"] == str(result.execution_id)
        for item in listing.json()["items"]
    )

    detail = client.get(f"/ai/executions/{result.execution_id}")
    assert detail.status_code == 200, detail.text
    assert detail.json()["result"]["safe_summary"] == "Order looked up."
    assert "order_number" not in str(detail.json()["result"])

    activity = client.get("/ai/activity?limit=5")
    assert activity.status_code == 200, activity.text
    assert any(
        item["execution_id"] == str(result.execution_id)
        for item in activity.json()["items"]
    )

    operations = client.get("/analytics/ai-operations")
    assert operations.status_code == 200, operations.text
    assert operations.json()["policy_blocked"] >= 0
    assert operations.json()["execution_failures"] >= 0


def test_unexpected_input_field_fails_validation(client: TestClient) -> None:
    configure_ai(client)
    context = create_support_context(client)

    async def execute():
        async with AsyncSessionLocal() as session:
            return await ActionExecutor(session).execute(
                tool_name="get_order",
                input={
                    "order_id": context["order"]["id"],
                    "python": "import os",
                },
                context=execution_context(context),
            )

    result = client.portal.call(execute)

    assert result.status == "failed"
    assert result.error_code == "validation_error"
    assert result.executed is False


def test_invalid_tenant_resource_rejected(client: TestClient) -> None:
    configure_ai(client)
    other_headers = create_workspace_headers(client)
    other_tenant_id = UUID(other_headers["X-Tenant-ID"])
    context = create_support_context(client)

    async def execute():
        async with AsyncSessionLocal() as session:
            return await ActionExecutor(session).execute(
                tool_name="get_order",
                input={"order_id": context["order"]["id"]},
                context=ToolExecutionContext(
                    tenant_id=other_tenant_id,
                ),
            )

    result = client.portal.call(execute)

    assert result.status == "blocked"
    assert result.error_code == "not_found"
    assert result.executed is False


def test_workspace_shutdown_blocks_execution(client: TestClient) -> None:
    configure_ai(client)
    disabled = client.patch(
        "/workspace/ai-configuration",
        json={"ai_enabled": False},
    )
    assert disabled.status_code == 200, disabled.text
    context = create_support_context(client)

    async def execute():
        async with AsyncSessionLocal() as session:
            return await ActionExecutor(session).execute(
                tool_name="search_knowledge",
                input={"query": "refund policy", "limit": 1},
                context=execution_context(context),
            )

    result = client.portal.call(execute)

    assert result.status == "blocked"
    assert result.error_code == "policy_blocked"
    assert result.result["blocking_reason"] == "workspace_ai_disabled"


def test_plan_restriction_blocks_execution(
    client: TestClient,
    monkeypatch,
) -> None:
    configure_ai(client)
    context = create_support_context(client)
    monkeypatch.setattr(
        EntitlementService,
        "is_entitled",
        staticmethod(lambda subscription, capability: False),
    )

    async def execute():
        async with AsyncSessionLocal() as session:
            return await ActionExecutor(session).execute(
                tool_name="get_ticket_context",
                input={},
                context=execution_context(context),
            )

    result = client.portal.call(execute)

    assert result.status == "blocked"
    assert result.result["blocking_reason"] == "plan_restricted"


def test_queue_human_only_blocks_execution(client: TestClient) -> None:
    configure_ai(client)
    context = create_support_context(client)
    queue = ensure_queue(client)
    updated = client.patch(
        f"/assignments/queues/{queue['id']}",
        json={"ai_handling_mode": "human_only"},
    )
    assert updated.status_code == 200, updated.text

    async def execute():
        async with AsyncSessionLocal() as session:
            return await ActionExecutor(session).execute(
                tool_name="get_ticket_context",
                input={},
                context=execution_context(
                    context,
                    queue_id=UUID(queue["id"]),
                ),
            )

    result = client.portal.call(execute)

    assert result.status == "blocked"
    assert result.result["blocking_reason"] == "queue_human_only"


def test_action_disabled_blocks_execution(client: TestClient) -> None:
    configure_ai(client)
    context = create_support_context(client)
    disabled = client.patch(
        "/ai/action-policies/order_tracking",
        json={
            "autonomy_level": "autonomous",
            "is_enabled": False,
            "approval_required": False,
        },
    )
    assert disabled.status_code == 200, disabled.text

    async def execute():
        async with AsyncSessionLocal() as session:
            return await ActionExecutor(session).execute(
                tool_name="get_order",
                input={"order_id": context["order"]["id"]},
                context=execution_context(context),
            )

    result = client.portal.call(execute)

    assert result.status == "blocked"
    assert result.result["blocking_reason"] == "action_disabled"


def test_approval_required_uses_existing_approval_path_idempotently(
    client: TestClient,
) -> None:
    configure_ai(client)
    context = create_support_context(client)
    agent_run = client.portal.call(create_agent_run, context)
    idempotency_key = f"approval-once-{uuid4()}"

    async def execute_twice():
        async with AsyncSessionLocal() as session:
            executor = ActionExecutor(session)
            first = await executor.execute(
                tool_name="request_approval",
                input={
                    "reason": "Supervisor should review the response.",
                    "draft_content": "Thanks for checking in.",
                    "action_type": "draft_review",
                },
                context=execution_context(
                    context,
                    agent_run_id=agent_run.id,
                    idempotency_key=idempotency_key,
                ),
            )
            second = await executor.execute(
                tool_name="request_approval",
                input={
                    "reason": "Supervisor should review the response.",
                    "draft_content": "Thanks for checking in.",
                    "action_type": "draft_review",
                },
                context=execution_context(
                    context,
                    agent_run_id=agent_run.id,
                    idempotency_key=idempotency_key,
                ),
            )
            return first, second

    first, second = client.portal.call(execute_twice)

    assert first.status == "waiting_approval"
    assert first.approval_request_id is not None
    assert second.approval_request_id == first.approval_request_id
    assert second.agent_step_id == first.agent_step_id


def test_handoff_tool_preserves_destination(client: TestClient) -> None:
    configure_ai(client)
    context = create_support_context(client)
    queue = ensure_queue(client)

    async def execute():
        async with AsyncSessionLocal() as session:
            return await ActionExecutor(session).execute(
                tool_name="request_handoff",
                input={
                    "reason": "tool_failure",
                    "target_queue_id": queue["id"],
                },
                context=execution_context(
                    context,
                    autonomous=False,
                ),
            )

    result = client.portal.call(execute)

    assert result.status in {"handoff_required", "waiting_approval"}
    if result.status == "handoff_required":
        assert result.result["target_queue_id"] == queue["id"]


def test_human_owned_conversation_allows_read_but_blocks_mutation(
    client: TestClient,
) -> None:
    configure_ai(client)
    context = create_support_context(client)
    takeover = client.post(
        f"/conversations/{context['conversation']['id']}/take-over",
    )
    assert takeover.status_code == 200, takeover.text

    async def execute():
        async with AsyncSessionLocal() as session:
            executor = ActionExecutor(session)
            read = await executor.execute(
                tool_name="get_ticket_context",
                input={},
                context=execution_context(context),
            )
            mutation = await executor.execute(
                tool_name="create_response_draft",
                input={"draft_text": "We can help with that."},
                context=execution_context(context),
            )
            return read, mutation

    read, mutation = client.portal.call(execute)

    assert read.status == "completed"
    assert mutation.status == "blocked"
    assert mutation.error_code == "permission_denied"
