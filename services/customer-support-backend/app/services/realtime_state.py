from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Literal

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BusinessRuleError, ResourceNotFoundError
from app.core.redis import redis_client
from app.models.message import Message, MessageSenderType, MessageVisibility
from app.services.message import MessageService
from app.services.realtime import (
    PRESENCE_TTL_SECONDS,
    TYPING_TTL_SECONDS,
    RealtimeEventPublisher,
    presence_key,
    typing_key,
)

ActorRole = Literal["customer", "support"]
ReceiptKind = Literal["delivered", "read"]


class RealtimeStateService:
    def __init__(
        self,
        session: AsyncSession,
        redis: Redis | None = None,
        publisher: RealtimeEventPublisher | None = None,
    ) -> None:
        self.session = session
        self.redis = redis or redis_client
        self.publisher = publisher or RealtimeEventPublisher(self.redis)
        self.message_service = MessageService(session)

    async def heartbeat_presence(
        self,
        *,
        ticket_id: uuid.UUID,
        actor_role: ActorRole,
    ) -> None:
        key = presence_key(ticket_id, actor_role)
        was_online = bool(await self.redis.exists(key))
        
        # Always update the TTL and value in Redis
        await self.redis.setex(
            key,
            PRESENCE_TTL_SECONDS,
            "online",
        )
        
        if not was_online:
            await self.publisher.publish_presence_changed(
                ticket_id=ticket_id,
                actor_role=actor_role,
                presence="online",
            )

    async def set_offline(
        self,
        *,
        ticket_id: uuid.UUID,
        actor_role: ActorRole,
    ) -> None:
        key = presence_key(ticket_id, actor_role)
        was_online = bool(await self.redis.delete(key))
        if was_online:
            await self.publisher.publish_presence_changed(
                ticket_id=ticket_id,
                actor_role=actor_role,
                presence="offline",
            )

    async def set_typing(
        self,
        *,
        ticket_id: uuid.UUID,
        actor_role: ActorRole,
        is_typing: bool,
    ) -> None:
        key = typing_key(ticket_id, actor_role)
        was_typing = bool(await self.redis.exists(key))
        expires_at = datetime.now(timezone.utc) + timedelta(
            seconds=TYPING_TTL_SECONDS
        )

        if is_typing:
            await self.redis.set(
                key,
                "typing",
                ex=TYPING_TTL_SECONDS,
            )
            if not was_typing:
                await self.publisher.publish_typing(
                    ticket_id=ticket_id,
                    actor_role=actor_role,
                    is_typing=True,
                    expires_at=expires_at,
                )
            return

        await self.redis.delete(key)
        if was_typing:
            await self.publisher.publish_typing(
                ticket_id=ticket_id,
                actor_role=actor_role,
                is_typing=False,
                expires_at=datetime.now(timezone.utc),
            )

    async def acknowledge_receipt(
        self,
        *,
        ticket_id: uuid.UUID,
        conversation_id: uuid.UUID,
        message_id: uuid.UUID,
        actor_role: ActorRole,
        receipt: ReceiptKind,
    ) -> Message:
        message = await self.message_service.get_message(message_id)
        if message.conversation_id != conversation_id:
            raise ResourceNotFoundError("Message not found.")
        if message.visibility != MessageVisibility.CUSTOMER_VISIBLE:
            raise BusinessRuleError(
                "Receipts are allowed only for customer-visible messages."
            )
        if actor_role == "customer":
            if message.sender_type == MessageSenderType.CUSTOMER:
                raise BusinessRuleError(
                    "Customers can acknowledge only support messages."
                )
        elif message.sender_type != MessageSenderType.CUSTOMER:
            raise BusinessRuleError(
                "Staff can acknowledge only customer messages."
            )

        now = datetime.now(timezone.utc)
        changed = False

        if message.delivered_at is None:
            message.delivered_at = now
            changed = True

        if receipt == "read" and message.read_at is None:
            message.read_at = now
            changed = True

        if changed:
            await self.session.commit()
            await self.session.refresh(message)
            await self.publisher.publish_receipt(
                ticket_id=ticket_id,
                conversation_id=conversation_id,
                message_id=message.id,
                receipt=receipt,
            )

        return message
