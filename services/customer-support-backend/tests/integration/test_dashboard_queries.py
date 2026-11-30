from uuid import UUID, uuid4

from fastapi.testclient import TestClient

from app.core.database import AsyncSessionLocal
from app.models.conversation import Conversation, ConversationOwnerType, ConversationRuntimeState
from app.models.tenant import LEGACY_TENANT_ID
from app.schemas.agent import AgentProcessRequest
from app.services.action_executor import ActionExecutor
from app.services.agent_run import AgentRunService
from tests.integration.test_action_executor import (
    configure_ai,
    create_support_context,
    create_user,
    execution_context,
    login_headers,
)


async def create_dashboard_agent_run(context: dict[str, object]):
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


def test_command_center_returns_ui_ready_snapshot(
    client: TestClient,
) -> None:
    configure_ai(client)
    context = create_support_context(client)

    async def execute_tool():
        async with AsyncSessionLocal() as session:
            return await ActionExecutor(session).execute(
                tool_name="get_order",
                input={"order_id": context["order"]["id"]},
                context=execution_context(
                    context,
                    idempotency_key=f"dashboard-command-{uuid4()}",
                ),
            )

    result = client.portal.call(execute_tool)
    assert result.execution_id is not None

    response = client.get("/dashboard/command-center")
    assert response.status_code == 200, response.text
    payload = response.json()

    assert payload["workspace"]["name"]
    assert payload["workspace"]["ai_enabled"] is True
    assert payload["operations"]["open_conversations"] >= 1
    assert payload["ai_performance"]["execution_failures"] >= 0
    assert isinstance(payload["queues"], list)
    assert any(
        item["execution_id"] == str(result.execution_id)
        for item in payload["recent_activity"]
    )
    assert "period" in payload


def test_supervisor_dashboard_rejects_support_agent(
    client: TestClient,
) -> None:
    support_agent = create_user(client, role="support_agent")
    headers = login_headers(client, support_agent)

    response = client.get("/dashboard/supervisor", headers=headers)

    assert response.status_code == 403


def test_inbox_rows_include_conversation_runtime_and_filters(
    client: TestClient,
) -> None:
    configure_ai(client)
    context = create_support_context(client)

    async def mark_ai_owned():
        async with AsyncSessionLocal() as session:
            conversation = await session.get(
                Conversation,
                UUID(context["conversation"]["id"]),
            )
            conversation.owner_type = ConversationOwnerType.AI
            conversation.runtime_state = ConversationRuntimeState.AI_WORKING
            await session.commit()

    client.portal.call(mark_ai_owned)

    response = client.get("/dashboard/inbox?owner_type=ai")
    assert response.status_code == 200, response.text
    payload = response.json()

    assert payload["total"] >= 1
    row = next(
        item
        for item in payload["items"]
        if item["conversation_id"] == context["conversation"]["id"]
    )
    assert row["ticket_id"] == context["ticket"]["id"]
    assert row["owner_type"] == "ai"
    assert row["runtime_state"] == "ai_working"
    assert row["latest_message_preview"] == "Can you check my order?"
    assert row["customer_name"]
    assert row["channel"] == "web_chat"


def test_conversation_workspace_includes_ai_execution_and_approvals(
    client: TestClient,
) -> None:
    configure_ai(client)
    context = create_support_context(client)
    agent_run = client.portal.call(create_dashboard_agent_run, context)

    async def request_approval():
        async with AsyncSessionLocal() as session:
            return await ActionExecutor(session).execute(
                tool_name="create_response_draft",
                input={"draft_text": "We can help with that."},
                context=execution_context(
                    context,
                    agent_run_id=agent_run.id,
                    idempotency_key=f"dashboard-workspace-{uuid4()}",
                ),
            )

    waiting = client.portal.call(request_approval)

    response = client.get(
        f"/dashboard/conversations/{context['conversation']['id']}/workspace"
    )
    assert response.status_code == 200, response.text
    payload = response.json()

    assert payload["workspace"]["ticket"]["id"] == context["ticket"]["id"]
    assert payload["ownership"]["runtime_state"] == "waiting_approval"
    assert payload["ai"]["latest_execution"]["id"] == str(waiting.execution_id)
    assert payload["ai"]["latest_execution"]["status"] == "waiting_approval"
    assert any(
        approval["id"] == str(waiting.approval_request_id)
        for approval in payload["approvals"]
    )
