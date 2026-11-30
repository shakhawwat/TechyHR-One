from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select

from app.core.database import AsyncSessionLocal
from app.models.conversation_summary import ConversationSummary
from app.models.message import Message
from app.models.message_attachment import MessageAttachment
from app.models.ticket_response_draft import TicketResponseDraft
from app.services.conversation_memory import ConversationMemoryService
from tests.integration.test_approvals import auth_headers, create_user


def _create_ticket_conversation(client) -> dict[str, object]:
    customer_user = create_user(client, role="customer")

    customer_response = client.post(
        "/customers",
        json={
            "user_id": customer_user["id"],
            "external_customer_id": f"EXT-{uuid4()}",
            "metadata_json": {},
        },
    )
    assert customer_response.status_code == 201
    customer = customer_response.json()

    ticket_response = client.post(
        "/tickets",
        json={
            "customer_id": customer["id"],
            "subject": "Where is my package?",
            "category": "order",
            "priority": "normal",
        },
    )
    assert ticket_response.status_code == 201
    ticket = ticket_response.json()

    conversation_response = client.post(
        "/conversations",
        json={
            "ticket_id": ticket["id"],
            "channel": "web_chat",
        },
    )
    assert conversation_response.status_code == 201
    conversation = conversation_response.json()

    customer_message_response = client.post(
        "/messages",
        headers=auth_headers(client, customer_user),
        json={
            "conversation_id": conversation["id"],
            "sender_type": "customer",
            "content": "Can you share the latest delivery status?",
            "model_generated": False,
            "message_metadata": {},
        },
    )
    assert customer_message_response.status_code == 201

    return {
        "ticket": ticket,
        "conversation": conversation,
    }


async def _generate_summary(conversation_id: str) -> dict[str, object]:
    async with AsyncSessionLocal() as session:
        summary = await ConversationMemoryService(session).generate_summary(
            conversation_id=UUID(conversation_id),
            force=True,
        )
        return {
            "id": str(summary.id),
            "conversation_id": str(summary.conversation_id),
        }


async def _draft_state(draft_id: str) -> dict[str, object] | None:
    async with AsyncSessionLocal() as session:
        draft = await session.get(TicketResponseDraft, UUID(draft_id))
        if draft is None:
            return None
        return {
            "status": draft.status.value,
            "sent_message_id": (
                str(draft.sent_message_id) if draft.sent_message_id else None
            ),
            "version": draft.version,
        }


async def _summary_state(summary_id: str) -> dict[str, object] | None:
    async with AsyncSessionLocal() as session:
        summary = await session.get(ConversationSummary, UUID(summary_id))
        if summary is None:
            return None
        return {
            "is_current": summary.is_current,
            "invalidated_at": summary.invalidated_at,
            "reason": summary.invalidation_reason,
        }


async def _message_count_for_draft(draft_id: str) -> int:
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(func.count())
            .select_from(Message)
            .where(
                Message.message_metadata["source_draft_id"].astext == draft_id
            )
        )
        return int(result.scalar_one())


async def _attachments_for_message(message_id: str) -> list[dict[str, object]]:
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(MessageAttachment).where(
                MessageAttachment.message_id == UUID(message_id)
            )
        )
        return [
            {
                "storage_key": attachment.storage_key,
                "file_name": attachment.file_name,
                "content_type": attachment.content_type,
                "file_size_bytes": attachment.file_size_bytes,
            }
            for attachment in result.scalars().all()
        ]


def test_send_response_draft_invalidates_current_summary(client) -> None:
    seeded = _create_ticket_conversation(client)
    conversation_id = seeded["conversation"]["id"]
    ticket_id = seeded["ticket"]["id"]

    assert client.portal is not None
    summary = client.portal.call(_generate_summary, conversation_id)

    create_draft_response = client.post(
        f"/tickets/{ticket_id}/response-drafts",
        json={"current_text": "Your package is currently in transit."},
    )
    assert create_draft_response.status_code == 201
    draft = create_draft_response.json()

    send_response = client.post(
        f"/tickets/{ticket_id}/response-drafts/{draft['id']}/send",
        json={"expected_version": draft["version"], "next_status": None},
    )

    assert send_response.status_code == 200
    payload = send_response.json()
    assert payload["message_id"] is not None
    assert payload["draft"]["status"] == "sent"

    draft_state = client.portal.call(_draft_state, draft["id"])
    assert draft_state is not None
    assert draft_state["status"] == "sent"
    assert draft_state["sent_message_id"] == payload["message_id"]

    summary_state = client.portal.call(_summary_state, summary["id"])
    assert summary_state is not None
    assert summary_state["is_current"] is False
    assert summary_state["invalidated_at"] is not None
    assert summary_state["reason"] == "draft_sent"


def test_send_response_draft_persists_attachments(client) -> None:
    seeded = _create_ticket_conversation(client)
    ticket_id = seeded["ticket"]["id"]

    create_draft_response = client.post(
        f"/tickets/{ticket_id}/response-drafts",
        json={"current_text": "Your package is currently in transit."},
    )
    assert create_draft_response.status_code == 201
    draft = create_draft_response.json()

    attachment = {
        "storage_key": f"staff-proof-{uuid4()}.png",
        "file_name": "staff-proof.png",
        "content_type": "image/png",
        "file_size_bytes": 1234,
    }
    send_response = client.post(
        f"/tickets/{ticket_id}/response-drafts/{draft['id']}/send",
        json={
            "expected_version": draft["version"],
            "next_status": None,
            "attachments": [attachment],
        },
    )

    assert send_response.status_code == 200
    payload = send_response.json()
    assert client.portal.call(_attachments_for_message, payload["message_id"]) == [
        attachment
    ]


def test_send_response_draft_rolls_back_when_summary_invalidation_fails(
    client,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seeded = _create_ticket_conversation(client)
    conversation_id = seeded["conversation"]["id"]
    ticket_id = seeded["ticket"]["id"]

    assert client.portal is not None
    summary = client.portal.call(_generate_summary, conversation_id)

    create_draft_response = client.post(
        f"/tickets/{ticket_id}/response-drafts",
        json={"current_text": "Your package is currently in transit."},
    )
    assert create_draft_response.status_code == 201
    draft = create_draft_response.json()

    async def fail_mark_summary_stale(self, *, ticket_id, reason):  # type: ignore[no-untyped-def]
        raise RuntimeError("summary invalidation failed")

    monkeypatch.setattr(
        ConversationMemoryService,
        "mark_summary_stale",
        fail_mark_summary_stale,
    )

    with pytest.raises(RuntimeError, match="summary invalidation failed"):
        client.post(
            f"/tickets/{ticket_id}/response-drafts/{draft['id']}/send",
            json={"expected_version": draft["version"], "next_status": None},
        )

    draft_state = client.portal.call(_draft_state, draft["id"])
    assert draft_state is not None
    assert draft_state["status"] == "draft"
    assert draft_state["sent_message_id"] is None
    assert draft_state["version"] == draft["version"]

    summary_state = client.portal.call(_summary_state, summary["id"])
    assert summary_state is not None
    assert summary_state["is_current"] is True
    assert summary_state["invalidated_at"] is None

    assert client.portal.call(_message_count_for_draft, draft["id"]) == 0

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
    from app.models.ticket import TicketStatus
    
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
