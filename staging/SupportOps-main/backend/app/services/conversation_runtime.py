from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.authorization import ensure_support_message_access
from app.core.exceptions import BusinessRuleError, ResourceNotFoundError
from app.models.agent_run import AgentRun
from app.models.conversation import (
    Conversation,
    ConversationOwnerType,
    ConversationRuntimeState,
)
from app.models.message import Message, MessageSenderType, MessageVisibility
from app.models.support_queue import SupportQueue
from app.models.tenant import Tenant, TenantMembershipRole
from app.models.ticket import Ticket
from app.models.ticket_assignment import TicketAssignment
from app.models.user import User
from app.schemas.conversation import (
    ConversationRuntimeRead,
    ConversationTransitionRead,
)
from app.schemas.message import MessageCreate, MessageRead
from app.services.message import MessageService
from app.services.realtime import RealtimeEventPublisher
from app.services.support_runtime import SupportRuntimeDecisionService
from app.services.ticket_summary import TicketSummaryService


class ConversationRuntimeService:
    def __init__(
        self,
        session: AsyncSession,
        publisher: RealtimeEventPublisher | None = None,
    ) -> None:
        self.session = session
        self.publisher = publisher or RealtimeEventPublisher()

    async def assign_to_ai(
        self,
        *,
        conversation_id: uuid.UUID,
        tenant_id: uuid.UUID,
        agent_run_id: uuid.UUID | None = None,
        commit: bool = True,
    ) -> Conversation:
        conversation, ticket = await self._conversation_and_ticket(
            conversation_id=conversation_id,
            tenant_id=tenant_id,
        )
        self._ensure_not_closed(conversation)

        agent_run = None
        if agent_run_id is not None:
            agent_run = await self.session.get(
                AgentRun,
                agent_run_id,
            )
            if (
                agent_run is None
                or agent_run.conversation_id != conversation.id
            ):
                raise ResourceNotFoundError("Agent run not found.")

        previous_state = conversation.runtime_state
        previous_owner = conversation.owner_type
        now = datetime.now(UTC)
        conversation.owner_type = ConversationOwnerType.AI
        conversation.owner_user_id = None
        conversation.owner_agent_run_id = (
            agent_run.id if agent_run is not None else agent_run_id
        )
        conversation.runtime_state = ConversationRuntimeState.AI_WORKING
        conversation.ownership_changed_at = now
        conversation.handoff_accepted_at = None

        await self._mark_summary_stale(ticket.id, "conversation_assigned_to_ai")
        await self._persist(commit=commit)
        await self._publish_owner_state(
            conversation,
            previous_owner=previous_owner,
            previous_state=previous_state,
        )
        await self.publisher.publish_ai_activity(
            ticket_id=ticket.id,
            conversation_id=conversation.id,
            event_type="ai.started",
            label="SupGent AI started working",
            agent_run_id=agent_run_id,
        )
        return conversation

    async def request_handoff(
        self,
        *,
        conversation_id: uuid.UUID,
        tenant_id: uuid.UUID,
        reason: str,
        target_queue_id: uuid.UUID | None = None,
        agent_run_id: uuid.UUID | None = None,
        commit: bool = True,
    ) -> Conversation:
        conversation, ticket = await self._conversation_and_ticket(
            conversation_id=conversation_id,
            tenant_id=tenant_id,
        )
        self._ensure_not_closed(conversation)
        if target_queue_id is not None:
            queue = await self.session.get(SupportQueue, target_queue_id)
            if queue is None or queue.tenant_id != tenant_id:
                raise ResourceNotFoundError("Support queue not found.")

        previous_state = conversation.runtime_state
        previous_owner = conversation.owner_type
        now = datetime.now(UTC)
        conversation.owner_type = ConversationOwnerType.UNASSIGNED
        conversation.owner_user_id = None
        conversation.owner_agent_run_id = agent_run_id
        conversation.runtime_state = ConversationRuntimeState.HANDOFF_PENDING
        conversation.ownership_changed_at = now
        conversation.handoff_reason = reason
        conversation.handoff_target_queue_id = target_queue_id
        conversation.handoff_requested_at = now
        conversation.handoff_accepted_at = None

        await self._record_timeline(
            conversation=conversation,
            content="Human support was requested for this conversation.",
            event_type="handoff_requested",
        )
        await self._mark_summary_stale(ticket.id, "handoff_requested")
        await self._persist(commit=commit)
        await self._publish_owner_state(
            conversation,
            previous_owner=previous_owner,
            previous_state=previous_state,
        )
        await self.publisher.publish_handoff_requested(
            ticket_id=ticket.id,
            conversation_id=conversation.id,
            reason=reason,
            target_queue_id=target_queue_id,
        )
        await self.publisher.publish_ai_activity(
            ticket_id=ticket.id,
            conversation_id=conversation.id,
            event_type="ai.handoff_requested",
            label="Human support requested",
            agent_run_id=agent_run_id,
        )
        return conversation

    async def take_over(
        self,
        *,
        conversation_id: uuid.UUID,
        tenant: Tenant,
        actor: User,
        actor_role: TenantMembershipRole,
    ) -> ConversationTransitionRead:
        conversation, ticket = await self._conversation_and_ticket(
            conversation_id=conversation_id,
            tenant_id=tenant.id,
        )
        self._ensure_not_closed(conversation)
        ensure_support_message_access(
            actor,
            ticket,
            role=actor_role,
        )

        previous_state = conversation.runtime_state
        previous_owner = conversation.owner_type
        now = datetime.now(UTC)
        conversation.owner_type = ConversationOwnerType.HUMAN
        conversation.owner_user_id = actor.id
        conversation.owner_agent_run_id = None
        conversation.runtime_state = ConversationRuntimeState.HUMAN_WORKING
        conversation.ownership_changed_at = now
        if previous_state == ConversationRuntimeState.HANDOFF_PENDING:
            conversation.handoff_accepted_at = now

        await self._record_timeline(
            conversation=conversation,
            content=f"{actor.full_name} joined the conversation.",
            event_type="human_joined",
        )
        await self._mark_summary_stale(ticket.id, "human_takeover")
        await self._persist(commit=True)
        await self._publish_owner_state(
            conversation,
            previous_owner=previous_owner,
            previous_state=previous_state,
        )
        await self.publisher.publish_human_joined(
            ticket_id=ticket.id,
            conversation_id=conversation.id,
            user_id=actor.id,
        )
        if conversation.handoff_accepted_at == now:
            await self.publisher.publish_handoff_accepted(
                ticket_id=ticket.id,
                conversation_id=conversation.id,
                owner_user_id=actor.id,
            )
        await self.session.refresh(conversation)
        return await self.transition_read(conversation)

    async def assign_to_human(
        self,
        *,
        conversation_id: uuid.UUID,
        tenant_id: uuid.UUID,
        owner_user_id: uuid.UUID,
        record_timeline: bool = True,
        commit: bool = True,
    ) -> Conversation:
        conversation, ticket = await self._conversation_and_ticket(
            conversation_id=conversation_id,
            tenant_id=tenant_id,
        )
        self._ensure_not_closed(conversation)
        user = await self.session.get(User, owner_user_id)
        if user is None:
            raise ResourceNotFoundError("User not found.")

        previous_state = conversation.runtime_state
        previous_owner = conversation.owner_type
        now = datetime.now(UTC)
        conversation.owner_type = ConversationOwnerType.HUMAN
        conversation.owner_user_id = owner_user_id
        conversation.owner_agent_run_id = None
        conversation.runtime_state = ConversationRuntimeState.HUMAN_WORKING
        conversation.ownership_changed_at = now
        if previous_state == ConversationRuntimeState.HANDOFF_PENDING:
            conversation.handoff_accepted_at = now

        if record_timeline:
            await self._record_timeline(
                conversation=conversation,
                content=f"{user.full_name} joined the conversation.",
                event_type="human_joined",
            )
        await self._mark_summary_stale(ticket.id, "human_assigned")
        await self._persist(commit=commit)
        await self._publish_owner_state(
            conversation,
            previous_owner=previous_owner,
            previous_state=previous_state,
        )
        await self.publisher.publish_human_joined(
            ticket_id=ticket.id,
            conversation_id=conversation.id,
            user_id=owner_user_id,
        )
        if conversation.handoff_accepted_at == now:
            await self.publisher.publish_handoff_accepted(
                ticket_id=ticket.id,
                conversation_id=conversation.id,
                owner_user_id=owner_user_id,
            )
        return conversation

    async def hand_back_to_ai(
        self,
        *,
        conversation_id: uuid.UUID,
        tenant: Tenant,
        actor: User,
        actor_role: TenantMembershipRole,
    ) -> ConversationTransitionRead:
        conversation, ticket = await self._conversation_and_ticket(
            conversation_id=conversation_id,
            tenant_id=tenant.id,
        )
        self._ensure_not_closed(conversation)
        ensure_support_message_access(
            actor,
            ticket,
            role=actor_role,
        )
        if conversation.owner_type != ConversationOwnerType.HUMAN:
            raise BusinessRuleError(
                "Only human-owned conversations can be handed back to AI."
            )

        assignment = await self._active_assignment(ticket.id)
        runtime_decision = await SupportRuntimeDecisionService(
            self.session
        ).decide(
            tenant=tenant,
            action_type="faq",
            channel=conversation.support_channel,
            queue=assignment.queue if assignment is not None else None,
        )
        if not runtime_decision.ai_allowed:
            raise BusinessRuleError(
                runtime_decision.blocking_reason or "ai_not_configured"
            )

        previous_state = conversation.runtime_state
        previous_owner = conversation.owner_type
        conversation.owner_type = ConversationOwnerType.AI
        conversation.owner_user_id = None
        conversation.owner_agent_run_id = None
        conversation.runtime_state = ConversationRuntimeState.AI_WORKING
        conversation.ownership_changed_at = datetime.now(UTC)
        conversation.handoff_accepted_at = None

        await self._record_timeline(
            conversation=conversation,
            content="Conversation handed back to SupGent AI.",
            event_type="handed_back_to_ai",
        )
        await self._mark_summary_stale(ticket.id, "handed_back_to_ai")
        await self._persist(commit=True)
        await self._publish_owner_state(
            conversation,
            previous_owner=previous_owner,
            previous_state=previous_state,
        )
        await self.publisher.publish_ai_activity(
            ticket_id=ticket.id,
            conversation_id=conversation.id,
            event_type="ai.started",
            label="SupGent AI resumed working",
        )
        await self.session.refresh(conversation)
        return await self.transition_read(conversation)

    async def mark_waiting_customer(
        self,
        *,
        conversation_id: uuid.UUID,
        tenant_id: uuid.UUID,
        commit: bool = True,
    ) -> Conversation:
        return await self._set_state(
            conversation_id=conversation_id,
            tenant_id=tenant_id,
            state=ConversationRuntimeState.WAITING_CUSTOMER,
            reason="waiting_customer",
            commit=commit,
        )

    async def mark_waiting_approval(
        self,
        *,
        conversation_id: uuid.UUID,
        tenant_id: uuid.UUID,
        agent_run_id: uuid.UUID | None = None,
        commit: bool = True,
    ) -> Conversation:
        conversation = await self._set_state(
            conversation_id=conversation_id,
            tenant_id=tenant_id,
            state=ConversationRuntimeState.WAITING_APPROVAL,
            reason="waiting_approval",
            commit=commit,
        )
        if agent_run_id is not None:
            await self.publisher.publish_ai_activity(
                ticket_id=conversation.ticket_id,
                conversation_id=conversation.id,
                event_type="ai.waiting_approval",
                label="Waiting for specialist approval",
                agent_run_id=agent_run_id,
            )
        return conversation

    async def _set_state(
        self,
        *,
        conversation_id: uuid.UUID,
        tenant_id: uuid.UUID,
        state: ConversationRuntimeState,
        reason: str,
        commit: bool,
    ) -> Conversation:
        conversation, ticket = await self._conversation_and_ticket(
            conversation_id=conversation_id,
            tenant_id=tenant_id,
        )
        self._ensure_not_closed(conversation)
        previous_state = conversation.runtime_state
        previous_owner = conversation.owner_type
        conversation.runtime_state = state
        await self._mark_summary_stale(ticket.id, reason)
        await self._persist(commit=commit)
        await self._publish_owner_state(
            conversation,
            previous_owner=previous_owner,
            previous_state=previous_state,
        )
        return conversation

    async def _conversation_and_ticket(
        self,
        *,
        conversation_id: uuid.UUID,
        tenant_id: uuid.UUID,
    ) -> tuple[Conversation, Ticket]:
        result = await self.session.execute(
            select(Conversation)
            .join(Ticket, Conversation.ticket_id == Ticket.id)
            .options(
                selectinload(Conversation.ticket),
                selectinload(Conversation.support_channel),
                selectinload(Conversation.owner_user),
            )
            .where(
                Conversation.id == conversation_id,
                Ticket.tenant_id == tenant_id,
            )
        )
        conversation = result.scalar_one_or_none()
        if conversation is None:
            raise ResourceNotFoundError("Conversation not found.")
        return conversation, conversation.ticket

    async def _active_assignment(
        self,
        ticket_id: uuid.UUID,
    ) -> TicketAssignment | None:
        result = await self.session.execute(
            select(TicketAssignment)
            .where(
                TicketAssignment.ticket_id == ticket_id,
                TicketAssignment.status == "active",
            )
            .options(selectinload(TicketAssignment.queue))
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def _record_timeline(
        self,
        *,
        conversation: Conversation,
        content: str,
        event_type: str,
    ) -> None:
        await MessageService(
            self.session
        ).create_message(
            MessageCreate(
                conversation_id=conversation.id,
                sender_id=None,
                sender_type=MessageSenderType.SYSTEM,
                visibility=MessageVisibility.CUSTOMER_VISIBLE,
                content=content,
                model_generated=False,
                message_metadata={
                    "timeline_event": event_type,
                    "runtime_state": conversation.runtime_state.value,
                    "owner_type": conversation.owner_type.value,
                },
            ),
            commit=False,
        )

    async def _mark_summary_stale(
        self,
        ticket_id: uuid.UUID,
        reason: str,
    ) -> None:
        await TicketSummaryService(
            self.session
        ).mark_stale(
            ticket_id=ticket_id,
            reason=reason,
            commit=False,
        )

    async def _persist(
        self,
        *,
        commit: bool,
    ) -> None:
        if commit:
            await self.session.commit()
        else:
            await self.session.flush()

    async def _publish_owner_state(
        self,
        conversation: Conversation,
        *,
        previous_owner: ConversationOwnerType,
        previous_state: ConversationRuntimeState,
    ) -> None:
        if previous_owner != conversation.owner_type:
            await self.publisher.publish_conversation_owner_changed(
                ticket_id=conversation.ticket_id,
                conversation_id=conversation.id,
                owner_type=conversation.owner_type.value,
                owner_user_id=conversation.owner_user_id,
                owner_agent_run_id=conversation.owner_agent_run_id,
            )
        if previous_state != conversation.runtime_state:
            await self.publisher.publish_conversation_state_changed(
                ticket_id=conversation.ticket_id,
                conversation_id=conversation.id,
                runtime_state=conversation.runtime_state.value,
            )

    @staticmethod
    def _ensure_not_closed(conversation: Conversation) -> None:
        if conversation.runtime_state == ConversationRuntimeState.RESOLVED:
            raise BusinessRuleError("Resolved conversations cannot change owner.")

    async def transition_read(
        self,
        conversation: Conversation,
    ) -> ConversationTransitionRead:
        from app.schemas.conversation import ConversationRead

        messages = (
            await self.session.scalars(
                select(Message)
                .where(Message.conversation_id == conversation.id)
                .options(selectinload(Message.attachments))
                .order_by(Message.created_at.asc(), Message.id.asc())
            )
        ).all()
        conversation_read = ConversationRead(
            id=conversation.id,
            created_at=conversation.created_at,
            updated_at=conversation.updated_at,
            ticket_id=conversation.ticket_id,
            support_channel_id=conversation.support_channel_id,
            status=conversation.status,
            channel=conversation.channel,
            last_message_at=conversation.last_message_at,
            owner=conversation.owner,
            runtime_state=conversation.runtime_state,
            ai_assistance_available=conversation.ai_assistance_available,
            handoff=conversation.handoff,
            ai_activity=conversation.ai_activity,
            messages=[MessageRead.model_validate(message) for message in messages],
        )
        return ConversationTransitionRead(
            conversation=conversation_read,
            runtime=ConversationRuntimeRead(
                owner=conversation.owner,
                runtime_state=conversation.runtime_state,
                ai_assistance_available=conversation.ai_assistance_available,
                handoff=conversation.handoff,
                ai_activity=conversation.ai_activity,
            ),
        )
