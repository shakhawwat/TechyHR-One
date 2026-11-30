from uuid import UUID

from sqlalchemy import func, select

from app.core.database import AsyncSessionLocal
from app.models.agent_run import AgentRiskLevel, AgentRun, AgentRunStatus
from app.models.approval_request import ApprovalRequest, ApprovalStatus
from tests.integration.test_approvals import auth_headers, create_user


async def _approval_count() -> int:
    async with AsyncSessionLocal() as session:
        return int(
            (
                await session.execute(
                    select(func.count()).select_from(ApprovalRequest)
                )
            ).scalar_one()
        )


def seed_approval(client) -> dict[str, object]:
    customer_user = create_user(client, role="customer")
    customer_response = client.post(
        "/customers",
        json={
            "user_id": customer_user["id"],
            "external_customer_id": f"APPROVAL-LIST-{customer_user['id']}",
            "metadata_json": {},
        },
    )
    assert customer_response.status_code == 201
    customer = customer_response.json()

    ticket_response = client.post(
        "/tickets",
        json={
            "customer_id": customer["id"],
            "subject": "Approval list refund request",
            "category": "refund",
            "priority": "normal",
        },
    )
    assert ticket_response.status_code == 201
    ticket = ticket_response.json()

    conversation_response = client.post(
        "/conversations",
        json={"ticket_id": ticket["id"], "channel": "web_chat"},
    )
    assert conversation_response.status_code == 201
    conversation = conversation_response.json()

    message_response = client.post(
        "/messages",
        headers=auth_headers(client, customer_user),
        json={
            "conversation_id": conversation["id"],
            "sender_type": "customer",
            "content": "Please refund this order.",
            "model_generated": False,
            "message_metadata": {},
        },
    )
    assert message_response.status_code == 201
    message = message_response.json()

    async def _seed() -> dict[str, object]:
        async with AsyncSessionLocal() as session:
            agent_run = AgentRun(
                ticket_id=UUID(ticket["id"]),
                conversation_id=UUID(conversation["id"]),
                triggering_message_id=UUID(message["id"]),
                status=AgentRunStatus.WAITING_FOR_APPROVAL,
                intent="refund_request",
                risk_level=AgentRiskLevel.HIGH,
                requires_approval=True,
                state_json={},
            )
            session.add(agent_run)
            await session.flush()
            approval = ApprovalRequest(
                agent_run_id=agent_run.id,
                requested_by_id=None,
                status=ApprovalStatus.PENDING,
                reason="Refund recommendation requires approval.",
                draft_content="Sensitive draft content should not be listed.",
                reviewer_notes="Private reviewer note.",
                approval_metadata={
                    "action_type": "refund_recommendation",
                    "reason_codes": ["policy_review"],
                    "raw_evidence": {"order_total": "75.00"},
                },
            )
            session.add(approval)
            await session.commit()
            await session.refresh(agent_run)
            await session.refresh(approval)
            return {
                "agent_run_id": str(agent_run.id),
                "approval_id": str(approval.id),
                "status": approval.status.value,
            }

    assert client.portal is not None
    seeded = client.portal.call(_seed)
    return {
        "customer_user": customer_user,
        "customer": customer,
        "ticket": ticket,
        "conversation": conversation,
        "message": message,
        "agent_run": {"id": seeded["agent_run_id"]},
        "approval": {
            "id": seeded["approval_id"],
            "status": seeded["status"],
            "approval_metadata": {
                "action_type": "refund_recommendation",
            },
        },
    }


def test_admin_can_list_approvals(client):
    seed_approval(client)

    response = client.get("/approvals")

    assert response.status_code == 200
    payload = response.json()
    assert set(payload) == {
        "items",
        "page",
        "page_size",
        "total",
        "total_pages",
    }
    assert payload["page"] == 1
    assert payload["page_size"] == 25
    assert payload["total"] >= 1
    assert payload["items"]


def test_customer_cannot_list_approvals(client):
    seeded = seed_approval(client)

    response = client.get(
        "/approvals",
        headers=auth_headers(client, seeded["customer_user"]),
    )

    assert response.status_code == 403


def test_approval_list_caps_page_size(client):
    response = client.get("/approvals", params={"page_size": 101})

    assert response.status_code == 422


def test_approval_list_filters_sorts_and_omits_sensitive_content(client):
    seeded = seed_approval(client)
    approval = seeded["approval"]
    ticket = seeded["ticket"]
    agent_run = seeded["agent_run"]

    response = client.get(
        "/approvals",
        params={
            "status": approval["status"],
            "action_type": approval["approval_metadata"]["action_type"],
            "ticket_id": ticket["id"],
            "agent_run_id": agent_run["id"],
            "search": ticket["ticket_number"],
            "sort_by": "action_type",
            "sort_order": "asc",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["items"]
    item = payload["items"][0]
    assert item["id"] == approval["id"]
    assert item["ticket_id"] == ticket["id"]
    assert item["agent_run_id"] == agent_run["id"]
    assert item["status"] == "pending"
    assert item["action_type"]
    assert "approval_metadata" not in item
    assert "draft_content" not in item
    assert "reviewer_notes" not in item
    assert "state_json" not in item


def test_approval_list_is_read_only(client):
    seed_approval(client)
    assert client.portal is not None
    before = client.portal.call(_approval_count)

    response = client.get("/approvals", params={"page_size": 5})

    assert response.status_code == 200
    after = client.portal.call(_approval_count)
    assert after == before


def test_approval_list_normalizes_legacy_action_type_aliases(client):
    seeded = seed_approval(client)

    async def _rewrite() -> None:
        async with AsyncSessionLocal() as session:
            approval = await session.get(
                ApprovalRequest,
                UUID(seeded["approval"]["id"]),
            )
            assert approval is not None
            approval.approval_metadata = {
                **(approval.approval_metadata or {}),
                "action_type": "payment_issue_review",
            }
            await session.commit()

    assert client.portal is not None
    client.portal.call(_rewrite)

    response = client.get(
        "/approvals",
        params={"action_type": "payment_issue_recommendation"},
    )

    assert response.status_code == 200
    assert response.json()["items"][0]["action_type"] == (
        "payment_issue_recommendation"
    )
