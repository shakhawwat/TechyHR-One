from sqlalchemy import func, select

from app.core.database import AsyncSessionLocal
from app.models.approval_request import ApprovalRequest
from app.models.conversation_summary import ConversationSummary
from app.models.memory_generation_event import MemoryGenerationEvent
from tests.integration.test_approvals import create_pending_approval


async def _read_counts() -> dict[str, int]:
    async with AsyncSessionLocal() as session:
        return {
            "approvals": int(
                (
                    await session.execute(
                        select(func.count()).select_from(ApprovalRequest)
                    )
                ).scalar_one()
            ),
            "summaries": int(
                (
                    await session.execute(
                        select(func.count()).select_from(ConversationSummary)
                    )
                ).scalar_one()
            ),
            "memory_events": int(
                (
                    await session.execute(
                        select(func.count()).select_from(MemoryGenerationEvent)
                    )
                ).scalar_one()
            ),
        }


def test_ticket_timeline_returns_real_operational_events(client):
    seeded = create_pending_approval(client)
    ticket_id = seeded["ticket"]["id"]

    response = client.get(f"/traces/tickets/{ticket_id}")

    assert response.status_code == 200
    payload = response.json()
    event_types = {item["event_type"] for item in payload["events"]}
    assert payload["total"] >= 4
    assert "ticket_created" in event_types
    assert "message_received" in event_types
    assert "agent_run_completed" in event_types
    assert "approval_pending" in event_types
    assert "lifecycle_changed" in event_types


def test_ticket_context_approval_id_resolves_to_approval_detail(client):
    seeded = create_pending_approval(client)
    ticket_id = seeded["ticket"]["id"]

    context_response = client.get(f"/memory/tickets/{ticket_id}/context")

    assert context_response.status_code == 200
    approval_id = context_response.json()["approval_state"]["approval_request_id"]

    approval_response = client.get(f"/ai/approvals/{approval_id}")

    assert approval_response.status_code == 200
    assert approval_response.json()["id"] == approval_id


def test_ticket_context_and_timeline_reads_do_not_mutate_memory_or_approvals(client):
    seeded = create_pending_approval(client)
    ticket_id = seeded["ticket"]["id"]
    assert client.portal is not None
    before = client.portal.call(_read_counts)

    assert client.get(f"/traces/tickets/{ticket_id}").status_code == 200
    assert client.get(f"/memory/tickets/{ticket_id}/context").status_code == 200
    approval_id = seeded["approval"]["id"]
    assert client.get(f"/ai/approvals/{approval_id}").status_code == 200

    after = client.portal.call(_read_counts)
    assert after == before
