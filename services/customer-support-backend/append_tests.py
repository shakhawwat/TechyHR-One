
new_tests = """
def test_draft_validation_empty_rejected(client) -> None:
    seeded = _create_ticket_conversation(client)
    ticket_id = seeded["ticket"]["id"]
    draft_response = client.post(
        f"/tickets/{ticket_id}/response-drafts",
        json={"current_text": "   "}
    )
    assert draft_response.status_code == 201
    draft = draft_response.json()
    send_response = client.post(
        f"/tickets/{ticket_id}/response-drafts/{draft['id']}/send",
        json={"expected_version": draft["version"], "next_status": None}
    )
    assert send_response.status_code == 422
    payload = send_response.json()
    assert payload["code"] == "draft_validation_failed"
    assert any(e["code"] == "empty_response" for e in payload["errors"])


def test_draft_validation_unsafe_promise_blocked(client) -> None:
    seeded = _create_ticket_conversation(client)
    ticket_id = seeded["ticket"]["id"]
    # Ticket status is waiting_for_agent by default, which is not waiting_for_approval
    # Wait, if it's not waiting_for_approval, refund execution is allowed!
    # So we need to set the ticket to waiting_for_approval to see it blocked.
    from app.core.database import SessionLocal
    from app.models.ticket import Ticket, TicketStatus
    
    client.portal.call(set_ticket_status, ticket_id, TicketStatus.WAITING_FOR_APPROVAL)
    
    draft_response = client.post(
        f"/tickets/{ticket_id}/response-drafts",
        json={"current_text": "Your replacement has been processed."}
    )
    assert draft_response.status_code == 201
    draft = draft_response.json()
    send_response = client.post(
        f"/tickets/{ticket_id}/response-drafts/{draft['id']}/send",
        json={"expected_version": draft["version"], "next_status": None}
    )
    assert send_response.status_code == 422
    payload = send_response.json()
    assert any(e["code"] == "unsupported_return_replacement_execution_claim" for e in payload["errors"])


def test_draft_validation_pending_approval_neutral_allowed(client) -> None:
    seeded = _create_ticket_conversation(client)
    ticket_id = seeded["ticket"]["id"]
    from app.models.ticket import TicketStatus
    client.portal.call(set_ticket_status, ticket_id, TicketStatus.WAITING_FOR_APPROVAL)
    
    draft_response = client.post(
        f"/tickets/{ticket_id}/response-drafts",
        json={"current_text": "I've reviewed your request. A supervisor is checking the replacement eligibility now, and we'll update you as soon as the review is complete."}
    )
    assert draft_response.status_code == 201
    draft = draft_response.json()
    send_response = client.post(
        f"/tickets/{ticket_id}/response-drafts/{draft['id']}/send",
        json={"expected_version": draft["version"], "next_status": None}
    )
    assert send_response.status_code == 200


def test_draft_cannot_be_sent_twice(client) -> None:
    seeded = _create_ticket_conversation(client)
    ticket_id = seeded["ticket"]["id"]
    draft_response = client.post(
        f"/tickets/{ticket_id}/response-drafts",
        json={"current_text": "Normal safe update."}
    )
    draft = draft_response.json()
    res1 = client.post(
        f"/tickets/{ticket_id}/response-drafts/{draft['id']}/send",
        json={"expected_version": draft["version"], "next_status": None}
    )
    assert res1.status_code == 200
    
    res2 = client.post(
        f"/tickets/{ticket_id}/response-drafts/{draft['id']}/send",
        json={"expected_version": draft["version"] + 1, "next_status": None}
    )
    assert res2.status_code == 422
    assert "already been sent" in res2.json()["detail"]

async def set_ticket_status(ticket_id: str, status):
    from app.core.database import AsyncSessionLocal
    from app.models.ticket import Ticket
    from uuid import UUID
    async with AsyncSessionLocal() as session:
        ticket = await session.get(Ticket, UUID(ticket_id))
        ticket.status = status
        await session.commit()
"""

with open("tests/integration/test_ticket_response_draft.py", "a") as f:
    f.write(new_tests)

