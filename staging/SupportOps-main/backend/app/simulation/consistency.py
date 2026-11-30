from typing import Any, Dict, List

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent_run import AgentRun
from app.models.conversation import Conversation
from app.models.customer import Customer
from app.models.message import Message
from app.models.ticket import Ticket
from app.models.ticket_assignment import TicketAssignment
from app.models.ticket_assignment_event import TicketAssignmentEvent
from app.models.ticket_lifecycle_event import TicketLifecycleEvent
from app.models.ticket_response_draft import (
    TicketResponseDraft,
    TicketResponseDraftStatus,
)
from app.models.user import User


SIMULATION_CUSTOMER_EMAIL_PATTERN = "customer-%@example.com"


async def run_consistency_audit(session: AsyncSession) -> List[Dict[str, Any]]:
    violations: List[Dict[str, Any]] = []
    session.expire_all()
    simulation_ticket_ids = (
        select(Ticket.id)
        .join(Customer, Customer.id == Ticket.customer_id)
        .join(User, User.id == Customer.user_id)
        .where(User.email.like(SIMULATION_CUSTOMER_EMAIL_PATTERN))
    )
    simulation_conversation_ids = select(Conversation.id).where(
        Conversation.ticket_id.in_(simulation_ticket_ids)
    )

    # 1. Ticket without conversation
    stmt = select(Ticket).where(
        Ticket.id.in_(simulation_ticket_ids),
        ~Ticket.id.in_(select(Conversation.ticket_id)),
    )
    res = await session.execute(stmt)
    for ticket in res.scalars().all():
        violations.append({
            "type": "ticket_without_conversation",
            "message": f"Ticket {ticket.ticket_number} ({ticket.id}) has no associated conversation.",
            "critical": True,
        })

    # 2. Message without conversation
    stmt = select(Message).where(
        Message.conversation_id.in_(simulation_conversation_ids),
        ~Message.conversation_id.in_(select(Conversation.id)),
    )
    res = await session.execute(stmt)
    for msg in res.scalars().all():
        violations.append({
            "type": "message_without_conversation",
            "message": f"Message {msg.id} is not associated with any valid conversation.",
            "critical": True,
        })

    # 3. Draft linked to wrong ticket
    # A draft's source_agent_run should match the draft's ticket_id
    stmt = select(TicketResponseDraft).join(
        AgentRun, TicketResponseDraft.source_agent_run_id == AgentRun.id
    ).where(
        TicketResponseDraft.ticket_id.in_(simulation_ticket_ids),
        TicketResponseDraft.ticket_id != AgentRun.ticket_id,
    )
    res = await session.execute(stmt)
    for draft in res.scalars().all():
        violations.append({
            "type": "draft_linked_to_wrong_ticket",
            "message": f"Draft {draft.id} has ticket_id {draft.ticket_id} but its agent run points to ticket_id {draft.source_agent_run.ticket_id}.",
            "critical": True,
        })

    # 4. Sent draft without sent message
    stmt = select(TicketResponseDraft).where(
        TicketResponseDraft.ticket_id.in_(simulation_ticket_ids),
        TicketResponseDraft.status == TicketResponseDraftStatus.SENT,
        TicketResponseDraft.sent_message_id.is_(None),
    )
    res = await session.execute(stmt)
    for draft in res.scalars().all():
        violations.append({
            "type": "sent_draft_without_sent_message",
            "message": f"Draft {draft.id} is marked as SENT but does not reference a sent_message_id.",
            "critical": True,
        })

    # 5. Duplicate customer-visible send
    # Check if there are multiple messages sent for the same ticket with identical draft contents
    # We can check this by grouping messages by conversation and content and checking if count > 1
    # For simulation purposes, check if a single ticket has multiple SENT drafts
    stmt = select(TicketResponseDraft.ticket_id).where(
        TicketResponseDraft.ticket_id.in_(simulation_ticket_ids)
    )
    res = await session.execute(stmt)
    ticket_ids = res.scalars().all()
    from collections import Counter
    counts = Counter(ticket_ids)
    for tid, count in counts.items():
        # Check count of sent drafts for this ticket
        stmt_sent = select(TicketResponseDraft).where(
            TicketResponseDraft.ticket_id == tid,
            TicketResponseDraft.status == TicketResponseDraftStatus.SENT,
        )
        res_sent = await session.execute(stmt_sent)
        sent_drafts = res_sent.scalars().all()
        if len(sent_drafts) > 1:
            violations.append({
                "type": "duplicate_customer_visible_send",
                "message": f"Ticket {tid} has {len(sent_drafts)} sent drafts (only 1 is expected).",
                "critical": True,
            })

    # 6. Assignment without event
    stmt = select(TicketAssignment).where(
        TicketAssignment.ticket_id.in_(simulation_ticket_ids),
        ~TicketAssignment.id.in_(select(TicketAssignmentEvent.assignment_id))
    )
    res = await session.execute(stmt)
    for assign in res.scalars().all():
        violations.append({
            "type": "assignment_without_event",
            "message": f"Assignment {assign.id} has no matching ticket assignment events.",
            "critical": False,
        })

    # 7. Lifecycle status inconsistent with latest event
    # Find the latest TicketLifecycleEvent for each ticket and compare to_status with ticket's status
    stmt = select(Ticket).where(Ticket.id.in_(simulation_ticket_ids))
    res = await session.execute(stmt)
    tickets = res.scalars().all()
    for ticket in tickets:
        stmt_event = (
            select(TicketLifecycleEvent)
            .where(TicketLifecycleEvent.ticket_id == ticket.id)
            .order_by(TicketLifecycleEvent.created_at.desc())
            .limit(1)
        )
        res_event = await session.execute(stmt_event)
        latest_event = res_event.scalar_one_or_none()
        if latest_event and latest_event.to_status != ticket.status.value:
            violations.append({
                "type": "lifecycle_status_inconsistent",
                "message": f"Ticket {ticket.ticket_number} status is '{ticket.status.value}' but latest lifecycle event says '{latest_event.to_status}'.",
                "critical": True,
            })

    return violations
