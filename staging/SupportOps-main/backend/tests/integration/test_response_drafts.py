from __future__ import annotations

from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.agent_run import AgentRun, AgentRunStatus
from app.models.approval_request import ApprovalRequest, ApprovalStatus
from app.models.ticket import Ticket, TicketStatus
from app.models.ticket_response_draft import (
    TicketResponseDraft,
    TicketResponseDraftStatus,
)
from scripts import bootstrap_admin
from tests.integration.test_approvals import auth_headers, create_user
from tests.integration.test_ticket_response_draft import _create_ticket_conversation


async def _set_assignee(ticket_id: str, user_id: str) -> None:
    from app.models.ticket import Ticket

    async with AsyncSessionLocal() as session:
        ticket = await session.get(Ticket, UUID(ticket_id))
        assert ticket is not None
        ticket.assigned_to_id = UUID(user_id)
        await session.commit()


async def _create_agent_run_with_approval(
    *,
    ticket_id: str,
    conversation_id: str,
    status: ApprovalStatus,
) -> dict[str, str]:
    from app.models.message import Message

    async with AsyncSessionLocal() as session:
        message = (
            await session.execute(
                select(Message).where(Message.conversation_id == UUID(conversation_id))
            )
        ).scalars().first()
        assert message is not None
        run = AgentRun(
            ticket_id=UUID(ticket_id),
            conversation_id=UUID(conversation_id),
            triggering_message_id=message.id,
            status=(
                AgentRunStatus.COMPLETED
                if status == ApprovalStatus.APPROVED
                else AgentRunStatus.WAITING_FOR_APPROVAL
            ),
            workflow_name="support_ticket_workflow",
            workflow_version="test",
            draft_response="We have issued a replacement.",
            requires_approval=True,
            state_json={},
        )
        session.add(run)
        await session.flush()
        approval = ApprovalRequest(
            agent_run_id=run.id,
            requested_by_id=None,
            reviewed_by_id=None,
            status=status,
            reason="Manual review required.",
            draft_content=run.draft_response or "",
            approval_metadata={},
        )
        session.add(approval)
        await session.commit()
        return {
            "agent_run_id": str(run.id),
            "approval_id": str(approval.id),
        }


async def _create_agent_run_with_approvals(
    *,
    ticket_id: str,
    conversation_id: str,
    statuses: list[ApprovalStatus],
    requires_approval: bool = True,
    run_status: AgentRunStatus | None = None,
) -> dict[str, object]:
    from app.models.message import Message

    async with AsyncSessionLocal() as session:
        message = (
            await session.execute(
                select(Message).where(Message.conversation_id == UUID(conversation_id))
            )
        ).scalars().first()
        assert message is not None
        if run_status is None:
            run_status = (
                AgentRunStatus.COMPLETED
                if statuses and all(
                    status == ApprovalStatus.APPROVED for status in statuses
                )
                else AgentRunStatus.WAITING_FOR_APPROVAL
            )
        run = AgentRun(
            ticket_id=UUID(ticket_id),
            conversation_id=UUID(conversation_id),
            triggering_message_id=message.id,
            status=run_status,
            workflow_name="support_ticket_workflow",
            workflow_version="test",
            draft_response="A reviewed response is available.",
            requires_approval=requires_approval,
            state_json={},
        )
        session.add(run)
        await session.flush()
        approvals: list[ApprovalRequest] = []
        for index, status in enumerate(statuses, start=1):
            approval = ApprovalRequest(
                agent_run_id=run.id,
                requested_by_id=None,
                reviewed_by_id=None,
                status=status,
                reason=f"Manual review required {index}.",
                draft_content=run.draft_response or "",
                approval_metadata={},
            )
            session.add(approval)
            approvals.append(approval)
        await session.commit()
        return {
            "agent_run_id": str(run.id),
            "approval_ids": [str(approval.id) for approval in approvals],
        }


async def _set_draft_status(
    draft_id: str,
    status: TicketResponseDraftStatus,
) -> None:
    async with AsyncSessionLocal() as session:
        draft = await session.get(TicketResponseDraft, UUID(draft_id))
        assert draft is not None
        draft.status = status
        await session.commit()


async def _set_ticket_status(ticket_id: str, status: TicketStatus) -> None:
    async with AsyncSessionLocal() as session:
        ticket = await session.get(Ticket, UUID(ticket_id))
        assert ticket is not None
        ticket.status = status
        await session.commit()


async def _get_ticket_status(ticket_id: str) -> str:
    async with AsyncSessionLocal() as session:
        ticket = await session.get(Ticket, UUID(ticket_id))
        assert ticket is not None
        return ticket.status.value


def _create_assigned_agent_context(client: TestClient) -> dict[str, object]:
    seeded = _create_ticket_conversation(client)
    agent = create_user(client, role="support_agent")
    client.portal.call(
        _set_assignee,
        seeded["ticket"]["id"],
        agent["id"],
    )
    return {
        **seeded,
        "agent": agent,
        "agent_headers": auth_headers(client, agent),
    }


def test_support_agent_cannot_access_another_agents_draft(
    client: TestClient,
) -> None:
    context = _create_assigned_agent_context(client)
    other_agent = create_user(client, role="support_agent")
    other_headers = auth_headers(client, other_agent)

    draft_response = client.post(
        f"/tickets/{context['ticket']['id']}/response-drafts",
        headers=context["agent_headers"],
        json={"current_text": "Safe customer update."},
    )
    assert draft_response.status_code == 201

    response = client.patch(
        f"/tickets/{context['ticket']['id']}/response-drafts/{draft_response.json()['id']}",
        headers=other_headers,
        json={
            "current_text": "Trying to edit another agent draft.",
            "expected_version": draft_response.json()["version"],
        },
    )

    assert response.status_code == 403


def test_support_agent_cannot_operate_with_mismatched_ticket_id(
    client: TestClient,
) -> None:
    first = _create_assigned_agent_context(client)
    second = _create_ticket_conversation(client)

    draft_response = client.post(
        f"/tickets/{first['ticket']['id']}/response-drafts",
        headers=first["agent_headers"],
        json={"current_text": "Safe customer update."},
    )
    assert draft_response.status_code == 201

    response = client.post(
        f"/tickets/{second['ticket']['id']}/response-drafts/{draft_response.json()['id']}/validate",
        headers=first["agent_headers"],
        json={},
    )

    assert response.status_code == 404


def test_support_agent_cannot_send_cross_ticket_draft(
    client: TestClient,
) -> None:
    first = _create_assigned_agent_context(client)
    second = _create_ticket_conversation(client)

    draft_response = client.post(
        f"/tickets/{first['ticket']['id']}/response-drafts",
        headers=first["agent_headers"],
        json={"current_text": "Safe customer update."},
    )
    assert draft_response.status_code == 201
    draft = draft_response.json()

    response = client.post(
        f"/tickets/{second['ticket']['id']}/response-drafts/{draft['id']}/send",
        headers=first["agent_headers"],
        json={"expected_version": draft["version"], "next_status": None},
    )

    assert response.status_code == 404


def test_minor_edit_does_not_bypass_pending_approval(
    client: TestClient,
) -> None:
    context = _create_assigned_agent_context(client)
    run = client.portal.call(
        _create_agent_run_with_approval,
        ticket_id=context["ticket"]["id"],
        conversation_id=context["conversation"]["id"],
        status=ApprovalStatus.PENDING,
    )
    draft_response = client.post(
        f"/tickets/{context['ticket']['id']}/response-drafts",
        headers=context["agent_headers"],
        json={
            "source_agent_run_id": run["agent_run_id"],
            "current_text": "A supervisor is reviewing replacement eligibility.",
        },
    )
    assert draft_response.status_code == 201
    draft = draft_response.json()

    update_response = client.patch(
        f"/tickets/{context['ticket']['id']}/response-drafts/{draft['id']}",
        headers=context["agent_headers"],
        json={
            "current_text": "A supervisor is reviewing replacement eligibility now.",
            "expected_version": draft["version"],
        },
    )
    assert update_response.status_code == 200

    send_response = client.post(
        f"/tickets/{context['ticket']['id']}/response-drafts/{draft['id']}/send",
        headers=context["agent_headers"],
        json={
            "expected_version": update_response.json()["version"],
            "next_status": None,
        },
    )

    assert send_response.status_code == 422
    assert send_response.json()["detail"] == "Approval is pending."


def test_approved_workflow_can_proceed_with_neutral_text(
    client: TestClient,
) -> None:
    context = _create_assigned_agent_context(client)
    run = client.portal.call(
        _create_agent_run_with_approval,
        ticket_id=context["ticket"]["id"],
        conversation_id=context["conversation"]["id"],
        status=ApprovalStatus.APPROVED,
    )
    draft_response = client.post(
        f"/tickets/{context['ticket']['id']}/response-drafts",
        headers=context["agent_headers"],
        json={
            "source_agent_run_id": run["agent_run_id"],
            "current_text": "Thanks. Your reviewed request is ready for the next support step.",
        },
    )
    assert draft_response.status_code == 201
    draft = draft_response.json()

    send_response = client.post(
        f"/tickets/{context['ticket']['id']}/response-drafts/{draft['id']}/send",
        headers=context["agent_headers"],
        json={"expected_version": draft["version"], "next_status": None},
    )

    assert send_response.status_code == 200


def test_old_approved_run_cannot_bypass_current_pending_run(
    client: TestClient,
) -> None:
    context = _create_assigned_agent_context(client)
    old_run = client.portal.call(
        _create_agent_run_with_approvals,
        ticket_id=context["ticket"]["id"],
        conversation_id=context["conversation"]["id"],
        statuses=[ApprovalStatus.APPROVED],
    )
    current_run = client.portal.call(
        _create_agent_run_with_approvals,
        ticket_id=context["ticket"]["id"],
        conversation_id=context["conversation"]["id"],
        statuses=[ApprovalStatus.PENDING],
    )
    assert current_run["approval_ids"]
    client.portal.call(
        _set_ticket_status,
        context["ticket"]["id"],
        TicketStatus.WAITING_FOR_APPROVAL,
    )

    draft_response = client.post(
        f"/tickets/{context['ticket']['id']}/response-drafts",
        headers=context["agent_headers"],
        json={
            "source_agent_run_id": old_run["agent_run_id"],
            "approval_request_id": old_run["approval_ids"][0],
            "current_text": "Thanks. The reviewed response is ready.",
        },
    )
    assert draft_response.status_code == 201
    draft = draft_response.json()

    send_response = client.post(
        f"/tickets/{context['ticket']['id']}/response-drafts/{draft['id']}/send",
        headers=context["agent_headers"],
        json={"expected_version": draft["version"], "next_status": None},
    )

    assert send_response.status_code == 200
    status = client.portal.call(_get_ticket_status, context["ticket"]["id"])
    assert status == TicketStatus.WAITING_FOR_APPROVAL.value


def test_non_approval_run_cannot_clear_waiting_for_approval(
    client: TestClient,
) -> None:
    context = _create_assigned_agent_context(client)
    run = client.portal.call(
        _create_agent_run_with_approvals,
        ticket_id=context["ticket"]["id"],
        conversation_id=context["conversation"]["id"],
        statuses=[],
        requires_approval=False,
        run_status=AgentRunStatus.COMPLETED,
    )
    client.portal.call(
        _set_ticket_status,
        context["ticket"]["id"],
        TicketStatus.WAITING_FOR_APPROVAL,
    )
    draft_response = client.post(
        f"/tickets/{context['ticket']['id']}/response-drafts",
        headers=context["agent_headers"],
        json={
            "source_agent_run_id": run["agent_run_id"],
            "current_text": "Thanks. We are continuing review.",
        },
    )
    assert draft_response.status_code == 201
    draft = draft_response.json()

    send_response = client.post(
        f"/tickets/{context['ticket']['id']}/response-drafts/{draft['id']}/send",
        headers=context["agent_headers"],
        json={"expected_version": draft["version"], "next_status": None},
    )

    assert send_response.status_code == 200
    status = client.portal.call(_get_ticket_status, context["ticket"]["id"])
    assert status == TicketStatus.WAITING_FOR_APPROVAL.value


def test_mixed_approved_and_pending_approvals_blocks_send(
    client: TestClient,
) -> None:
    context = _create_assigned_agent_context(client)
    run = client.portal.call(
        _create_agent_run_with_approvals,
        ticket_id=context["ticket"]["id"],
        conversation_id=context["conversation"]["id"],
        statuses=[ApprovalStatus.APPROVED, ApprovalStatus.PENDING],
    )
    draft_response = client.post(
        f"/tickets/{context['ticket']['id']}/response-drafts",
        headers=context["agent_headers"],
        json={
            "source_agent_run_id": run["agent_run_id"],
            "approval_request_id": run["approval_ids"][0],
            "current_text": "Thanks. The reviewed response is ready.",
        },
    )
    assert draft_response.status_code == 201
    draft = draft_response.json()

    send_response = client.post(
        f"/tickets/{context['ticket']['id']}/response-drafts/{draft['id']}/send",
        headers=context["agent_headers"],
        json={"expected_version": draft["version"], "next_status": None},
    )

    assert send_response.status_code == 422
    assert send_response.json()["detail"] == "Approval is pending."


def test_cancelled_approval_blocks_send(
    client: TestClient,
) -> None:
    context = _create_assigned_agent_context(client)
    run = client.portal.call(
        _create_agent_run_with_approvals,
        ticket_id=context["ticket"]["id"],
        conversation_id=context["conversation"]["id"],
        statuses=[ApprovalStatus.CANCELLED],
    )
    draft_response = client.post(
        f"/tickets/{context['ticket']['id']}/response-drafts",
        headers=context["agent_headers"],
        json={
            "source_agent_run_id": run["agent_run_id"],
            "current_text": "Thanks. We are still reviewing this request.",
        },
    )
    assert draft_response.status_code == 201
    draft = draft_response.json()

    send_response = client.post(
        f"/tickets/{context['ticket']['id']}/response-drafts/{draft['id']}/send",
        headers=context["agent_headers"],
        json={"expected_version": draft["version"], "next_status": None},
    )

    assert send_response.status_code == 422
    assert send_response.json()["detail"] == "Approval was cancelled."


def test_draft_approval_must_belong_to_source_run(
    client: TestClient,
) -> None:
    context = _create_assigned_agent_context(client)
    first = client.portal.call(
        _create_agent_run_with_approvals,
        ticket_id=context["ticket"]["id"],
        conversation_id=context["conversation"]["id"],
        statuses=[ApprovalStatus.PENDING],
    )
    second = client.portal.call(
        _create_agent_run_with_approvals,
        ticket_id=context["ticket"]["id"],
        conversation_id=context["conversation"]["id"],
        statuses=[ApprovalStatus.PENDING],
    )

    response = client.post(
        f"/tickets/{context['ticket']['id']}/response-drafts",
        headers=context["agent_headers"],
        json={
            "source_agent_run_id": first["agent_run_id"],
            "approval_request_id": second["approval_ids"][0],
            "current_text": "Trying to bind the wrong approval.",
        },
    )

    assert response.status_code == 422
    assert response.json()["detail"] == "Draft approval is not linked to the source run."


def test_draft_approval_must_belong_to_url_ticket(
    client: TestClient,
) -> None:
    first = _create_assigned_agent_context(client)
    second = _create_ticket_conversation(client)
    run = client.portal.call(
        _create_agent_run_with_approvals,
        ticket_id=second["ticket"]["id"],
        conversation_id=second["conversation"]["id"],
        statuses=[ApprovalStatus.PENDING],
    )

    response = client.post(
        f"/tickets/{first['ticket']['id']}/response-drafts",
        headers=first["agent_headers"],
        json={
            "source_agent_run_id": run["agent_run_id"],
            "approval_request_id": run["approval_ids"][0],
            "current_text": "Trying to bind another ticket approval.",
        },
    )

    assert response.status_code == 422
    assert response.json()["detail"] == "Draft source run is not linked to this ticket."


def test_only_authoritative_approved_workflow_clears_waiting_state(
    client: TestClient,
) -> None:
    context = _create_assigned_agent_context(client)
    run = client.portal.call(
        _create_agent_run_with_approvals,
        ticket_id=context["ticket"]["id"],
        conversation_id=context["conversation"]["id"],
        statuses=[ApprovalStatus.APPROVED],
    )
    client.portal.call(
        _set_ticket_status,
        context["ticket"]["id"],
        TicketStatus.WAITING_FOR_APPROVAL,
    )
    draft_response = client.post(
        f"/tickets/{context['ticket']['id']}/response-drafts",
        headers=context["agent_headers"],
        json={
            "source_agent_run_id": run["agent_run_id"],
            "approval_request_id": run["approval_ids"][0],
            "current_text": "Thanks. The reviewed response is ready.",
        },
    )
    assert draft_response.status_code == 201
    draft = draft_response.json()

    send_response = client.post(
        f"/tickets/{context['ticket']['id']}/response-drafts/{draft['id']}/send",
        headers=context["agent_headers"],
        json={"expected_version": draft["version"], "next_status": None},
    )

    assert send_response.status_code == 200
    status = client.portal.call(_get_ticket_status, context["ticket"]["id"])
    assert status == TicketStatus.IN_PROGRESS.value


def test_rejected_workflow_cannot_send(
    client: TestClient,
) -> None:
    context = _create_assigned_agent_context(client)
    run = client.portal.call(
        _create_agent_run_with_approval,
        ticket_id=context["ticket"]["id"],
        conversation_id=context["conversation"]["id"],
        status=ApprovalStatus.REJECTED,
    )
    draft_response = client.post(
        f"/tickets/{context['ticket']['id']}/response-drafts",
        headers=context["agent_headers"],
        json={
            "source_agent_run_id": run["agent_run_id"],
            "current_text": "Thanks. We are still reviewing this request.",
        },
    )
    assert draft_response.status_code == 201
    draft = draft_response.json()

    send_response = client.post(
        f"/tickets/{context['ticket']['id']}/response-drafts/{draft['id']}/send",
        headers=context["agent_headers"],
        json={"expected_version": draft["version"], "next_status": None},
    )

    assert send_response.status_code == 422
    assert send_response.json()["detail"] == "Approval was rejected."


def test_supervisor_can_operate_on_draft_for_unassigned_ticket(
    client: TestClient,
) -> None:
    seeded = _create_ticket_conversation(client)
    draft_response = client.post(
        f"/tickets/{seeded['ticket']['id']}/response-drafts",
        json={"current_text": "Supervisor-safe update."},
    )
    assert draft_response.status_code == 201
    draft = draft_response.json()

    send_response = client.post(
        f"/tickets/{seeded['ticket']['id']}/response-drafts/{draft['id']}/send",
        json={"expected_version": draft["version"], "next_status": None},
    )

    assert send_response.status_code == 200


def test_stale_version_protection_still_blocks_send(
    client: TestClient,
) -> None:
    context = _create_assigned_agent_context(client)
    draft_response = client.post(
        f"/tickets/{context['ticket']['id']}/response-drafts",
        headers=context["agent_headers"],
        json={"current_text": "Safe update."},
    )
    assert draft_response.status_code == 201
    draft = draft_response.json()

    update_response = client.patch(
        f"/tickets/{context['ticket']['id']}/response-drafts/{draft['id']}",
        headers=context["agent_headers"],
        json={
            "current_text": "Updated safe message.",
            "expected_version": draft["version"],
        },
    )
    assert update_response.status_code == 200

    send_response = client.post(
        f"/tickets/{context['ticket']['id']}/response-drafts/{draft['id']}/send",
        headers=context["agent_headers"],
        json={"expected_version": draft["version"], "next_status": None},
    )

    assert send_response.status_code == 422
    assert "stale version" in send_response.json()["detail"]


def test_discarded_and_sent_drafts_remain_blocked(
    client: TestClient,
) -> None:
    first = _create_assigned_agent_context(client)
    first_draft_response = client.post(
        f"/tickets/{first['ticket']['id']}/response-drafts",
        headers=first["agent_headers"],
        json={"current_text": "Safe update."},
    )
    assert first_draft_response.status_code == 201
    first_draft = first_draft_response.json()

    discard_response = client.post(
        f"/tickets/{first['ticket']['id']}/response-drafts/{first_draft['id']}/discard",
        headers=first["agent_headers"],
    )
    assert discard_response.status_code == 204

    discarded_send = client.post(
        f"/tickets/{first['ticket']['id']}/response-drafts/{first_draft['id']}/send",
        headers=first["agent_headers"],
        json={"expected_version": first_draft["version"], "next_status": None},
    )
    assert discarded_send.status_code == 422
    assert "discarded" in discarded_send.json()["detail"]

    second = _create_assigned_agent_context(client)
    second_draft_response = client.post(
        f"/tickets/{second['ticket']['id']}/response-drafts",
        headers=second["agent_headers"],
        json={"current_text": "Another safe update."},
    )
    assert second_draft_response.status_code == 201
    second_draft = second_draft_response.json()

    send_response = client.post(
        f"/tickets/{second['ticket']['id']}/response-drafts/{second_draft['id']}/send",
        headers=second["agent_headers"],
        json={"expected_version": second_draft["version"], "next_status": None},
    )
    assert send_response.status_code == 200

    edit_sent = client.patch(
        f"/tickets/{second['ticket']['id']}/response-drafts/{second_draft['id']}",
        headers=second["agent_headers"],
        json={
            "current_text": "Edit after send.",
            "expected_version": send_response.json()["draft"]["version"],
        },
    )
    assert edit_sent.status_code == 422
    assert "already been sent" in edit_sent.json()["detail"]


def test_next_status_is_rejected_explicitly(
    client: TestClient,
) -> None:
    context = _create_assigned_agent_context(client)
    draft_response = client.post(
        f"/tickets/{context['ticket']['id']}/response-drafts",
        headers=context["agent_headers"],
        json={"current_text": "Safe update."},
    )
    assert draft_response.status_code == 201
    draft = draft_response.json()

    send_response = client.post(
        f"/tickets/{context['ticket']['id']}/response-drafts/{draft['id']}/send",
        headers=context["agent_headers"],
        json={"expected_version": draft["version"], "next_status": "resolved"},
    )

    assert send_response.status_code == 422
    assert "next_status transitions are not supported" in send_response.json()["detail"]


def test_bootstrap_refuses_when_any_administrator_exists(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        "SUPPORTOPS_BOOTSTRAP_ADMIN_EMAIL",
        "second-bootstrap-admin@example.com",
    )
    monkeypatch.setenv(
        "SUPPORTOPS_BOOTSTRAP_ADMIN_PASSWORD",
        "not-logged-secret",
    )

    with pytest.raises(RuntimeError, match="Administrator bootstrap already exists"):
        client.portal.call(bootstrap_admin.main)
