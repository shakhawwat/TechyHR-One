from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import AsyncIterator
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import Request
from pydantic import TypeAdapter
from redis.asyncio import Redis

from app.core.redis import redis_client
from app.models.message import Message, MessageVisibility
from app.schemas.realtime import (
    AIActivityEvent,
    ConversationOwnerChangedEvent,
    ConversationStateChangedEvent,
    HandoffAcceptedEvent,
    HandoffRequestedEvent,
    HumanJoinedEvent,
    MessageCommittedEvent,
    PresenceChangedEvent,
    ReceiptEvent,
    RealtimeEvent,
    TypingEvent,
)


logger = logging.getLogger(__name__)

HEARTBEAT_SECONDS = 15
PRESENCE_TTL_SECONDS = 45
TYPING_TTL_SECONDS = 8

RealtimeEventAdapter = TypeAdapter(RealtimeEvent)


def ticket_channel(ticket_id: uuid.UUID) -> str:
    return f"supportops:realtime:ticket:{ticket_id}"


def presence_key(ticket_id: uuid.UUID, actor_role: str) -> str:
    if actor_role == "customer":
        return f"supportops:presence:ticket:{ticket_id}:customer"
    return f"supportops:presence:ticket:{ticket_id}:support"


def typing_key(ticket_id: uuid.UUID, actor_role: str) -> str:
    return f"supportops:typing:ticket:{ticket_id}:{actor_role}"


def _encode_event(event: RealtimeEvent) -> str:
    return event.model_dump_json()


def _format_sse(
    event: RealtimeEvent,
) -> str:
    return (
        f"id: {event.event_id}\n"
        f"event: {event.event_type}\n"
        f"data: {_encode_event(event)}\n\n"
    )


class RealtimeEventPublisher:
    def __init__(
        self,
        redis: Redis | None = None,
    ) -> None:
        self.redis = redis or redis_client

    async def publish_message_committed(
        self,
        *,
        ticket_id: uuid.UUID,
        message: Message,
    ) -> MessageCommittedEvent | None:
        if message.visibility != MessageVisibility.CUSTOMER_VISIBLE:
            return None

        event = MessageCommittedEvent(
            event_id=uuid.uuid4(),
            event_type="message.committed",
            ticket_id=ticket_id,
            conversation_id=message.conversation_id,
            message_id=message.id,
            occurred_at=datetime.now(timezone.utc),
        )

        try:
            await self.redis.publish(
                ticket_channel(ticket_id),
                _encode_event(event),
            )
        except Exception:
            logger.warning(
                "Failed to publish realtime event",
                extra={
                    "event_type": event.event_type,
                    "ticket_id": str(event.ticket_id),
                    "conversation_id": str(event.conversation_id),
                    "message_id": str(event.message_id),
                },
                exc_info=True,
            )
            return None

        logger.info(
            "Published realtime event",
            extra={
                "event_type": event.event_type,
                "ticket_id": str(event.ticket_id),
                "conversation_id": str(event.conversation_id),
                "message_id": str(event.message_id),
            },
        )
        return event

    async def publish_presence_changed(
        self,
        *,
        ticket_id: uuid.UUID,
        actor_role: Literal["customer", "support"],
        presence: Literal["online", "offline"],
    ) -> PresenceChangedEvent | None:
        event = PresenceChangedEvent(
            event_id=uuid.uuid4(),
            event_type="presence.changed",
            ticket_id=ticket_id,
            actor_role=actor_role,
            presence=presence,
            occurred_at=datetime.now(timezone.utc),
        )
        return await self._publish(event)

    async def publish_typing(
        self,
        *,
        ticket_id: uuid.UUID,
        actor_role: Literal["customer", "support"],
        is_typing: bool,
        expires_at: datetime | None = None,
    ) -> TypingEvent | None:
        event = TypingEvent(
            event_id=uuid.uuid4(),
            event_type="typing.started" if is_typing else "typing.stopped",
            ticket_id=ticket_id,
            actor_role=actor_role,
            is_typing=is_typing,
            expires_at=expires_at
            or datetime.now(timezone.utc)
            + timedelta(seconds=TYPING_TTL_SECONDS),
            occurred_at=datetime.now(timezone.utc),
        )
        return await self._publish(event)

    async def publish_receipt(
        self,
        *,
        ticket_id: uuid.UUID,
        conversation_id: uuid.UUID,
        message_id: uuid.UUID,
        receipt: Literal["delivered", "read"],
    ) -> ReceiptEvent | None:
        event = ReceiptEvent(
            event_id=uuid.uuid4(),
            event_type=(
                "message.delivered"
                if receipt == "delivered"
                else "message.read"
            ),
            ticket_id=ticket_id,
            conversation_id=conversation_id,
            message_id=message_id,
            receipt=receipt,
            occurred_at=datetime.now(timezone.utc),
        )
        return await self._publish(event)

    async def publish_conversation_owner_changed(
        self,
        *,
        ticket_id: uuid.UUID,
        conversation_id: uuid.UUID,
        owner_type: Literal["ai", "human", "unassigned"],
        owner_user_id: uuid.UUID | None = None,
        owner_agent_run_id: uuid.UUID | None = None,
    ) -> ConversationOwnerChangedEvent | None:
        event = ConversationOwnerChangedEvent(
            event_id=uuid.uuid4(),
            event_type="conversation.owner_changed",
            ticket_id=ticket_id,
            conversation_id=conversation_id,
            owner_type=owner_type,
            owner_user_id=owner_user_id,
            owner_agent_run_id=owner_agent_run_id,
            occurred_at=datetime.now(timezone.utc),
        )
        return await self._publish(event)

    async def publish_conversation_state_changed(
        self,
        *,
        ticket_id: uuid.UUID,
        conversation_id: uuid.UUID,
        runtime_state: str,
    ) -> ConversationStateChangedEvent | None:
        event = ConversationStateChangedEvent(
            event_id=uuid.uuid4(),
            event_type="conversation.state_changed",
            ticket_id=ticket_id,
            conversation_id=conversation_id,
            runtime_state=runtime_state,
            occurred_at=datetime.now(timezone.utc),
        )
        return await self._publish(event)

    async def publish_handoff_requested(
        self,
        *,
        ticket_id: uuid.UUID,
        conversation_id: uuid.UUID,
        reason: str | None,
        target_queue_id: uuid.UUID | None,
    ) -> HandoffRequestedEvent | None:
        event = HandoffRequestedEvent(
            event_id=uuid.uuid4(),
            event_type="handoff.requested",
            ticket_id=ticket_id,
            conversation_id=conversation_id,
            reason=reason,
            target_queue_id=target_queue_id,
            occurred_at=datetime.now(timezone.utc),
        )
        return await self._publish(event)

    async def publish_handoff_accepted(
        self,
        *,
        ticket_id: uuid.UUID,
        conversation_id: uuid.UUID,
        owner_user_id: uuid.UUID,
    ) -> HandoffAcceptedEvent | None:
        event = HandoffAcceptedEvent(
            event_id=uuid.uuid4(),
            event_type="handoff.accepted",
            ticket_id=ticket_id,
            conversation_id=conversation_id,
            owner_user_id=owner_user_id,
            occurred_at=datetime.now(timezone.utc),
        )
        return await self._publish(event)

    async def publish_human_joined(
        self,
        *,
        ticket_id: uuid.UUID,
        conversation_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> HumanJoinedEvent | None:
        event = HumanJoinedEvent(
            event_id=uuid.uuid4(),
            event_type="human.joined",
            ticket_id=ticket_id,
            conversation_id=conversation_id,
            user_id=user_id,
            occurred_at=datetime.now(timezone.utc),
        )
        return await self._publish(event)

    async def publish_ai_activity(
        self,
        *,
        ticket_id: uuid.UUID,
        conversation_id: uuid.UUID,
        event_type: Literal[
            "ai.started",
            "ai.step_started",
            "ai.step_completed",
            "ai.waiting_approval",
            "ai.blocked",
            "ai.completed",
            "ai.handoff_requested",
        ],
        label: str,
        agent_run_id: uuid.UUID | None = None,
        agent_step_id: uuid.UUID | None = None,
        visibility: Literal["customer", "staff"] = "customer",
    ) -> AIActivityEvent | None:
        event = AIActivityEvent(
            event_id=uuid.uuid4(),
            event_type=event_type,
            ticket_id=ticket_id,
            conversation_id=conversation_id,
            label=label,
            agent_run_id=agent_run_id,
            agent_step_id=agent_step_id,
            visibility=visibility,
            occurred_at=datetime.now(timezone.utc),
        )
        return await self._publish(event)

    async def _publish(
        self,
        event: RealtimeEvent,
    ) -> RealtimeEvent | None:
        try:
            await self.redis.publish(
                ticket_channel(event.ticket_id),
                _encode_event(event),
            )
        except Exception:
            logger.warning(
                "Failed to publish realtime event",
                extra={
                    "event_type": event.event_type,
                    "ticket_id": str(event.ticket_id),
                },
                exc_info=True,
            )
            return None

        return event


class RealtimeEventStream:
    def __init__(
        self,
        redis: Redis | None = None,
    ) -> None:
        self.redis = redis or redis_client

    async def stream_ticket_events(
        self,
        *,
        request: Request,
        ticket_id: uuid.UUID,
    ) -> AsyncIterator[str]:
        channel = ticket_channel(ticket_id)
        pubsub = self.redis.pubsub()
        await pubsub.subscribe(channel)
        try:
            yield ": connected\n\n"
            for actor_role in ("customer", "support"):
                if await self.redis.exists(
                    presence_key(ticket_id, actor_role)
                ):
                    yield _format_sse(
                        PresenceChangedEvent(
                            event_id=uuid.uuid4(),
                            event_type="presence.changed",
                            ticket_id=ticket_id,
                            actor_role=actor_role,
                            presence="online",
                            occurred_at=datetime.now(timezone.utc),
                        )
                    )

            while not await request.is_disconnected():
                message = await pubsub.get_message(
                    ignore_subscribe_messages=True,
                    timeout=HEARTBEAT_SECONDS,
                )
                if message is None:
                    yield ": keep-alive\n\n"
                    continue

                data = message.get("data")
                if not isinstance(data, str):
                    continue

                try:
                    event = RealtimeEventAdapter.validate_json(data)
                except Exception:
                    logger.warning(
                        "Dropped invalid realtime event payload",
                        extra={"ticket_id": str(ticket_id)},
                        exc_info=True,
                    )
                    continue

                yield _format_sse(event)
                await asyncio.sleep(0)
        finally:
            await pubsub.unsubscribe(channel)
            await pubsub.aclose()
