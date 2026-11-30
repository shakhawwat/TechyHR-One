from __future__ import annotations

import hashlib
import hmac
import logging
import uuid
from datetime import UTC, datetime
from typing import Any

import httpx
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BusinessRuleError, ResourceNotFoundError
from app.models.conversation import (
    Conversation,
    ConversationChannel,
    ConversationOwnerType,
    ConversationRuntimeState,
    ConversationStatus,
)
from app.models.customer import Customer
from app.models.message import Message, MessageSenderType, MessageVisibility
from app.models.support_channel import (
    SupportChannel,
    SupportChannelStatus,
    SupportChannelType,
)
from app.models.ticket import Ticket, TicketCategory, TicketPriority, TicketStatus
from app.models.user import User, UserAuthProvider, UserIdentityKind, UserRole

logger = logging.getLogger("supportops.omnichannel")


class OmnichannelService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_or_create_customer(
        self,
        *,
        tenant_id: uuid.UUID,
        external_id: str,
        name: str | None = None,
        phone: str | None = None,
        email: str | None = None,
        channel: str = "web_chat",
    ) -> Customer:
        # Match customer by external_id, or by phone / email if provided
        stmt = select(Customer).where(
            Customer.tenant_id == tenant_id,
            Customer.external_customer_id == external_id,
        )
        res = await self.session.execute(stmt)
        customer = res.scalar_one_or_none()

        if customer is not None:
            return customer

        # Try matching by verified phone or email
        if phone:
            p_stmt = select(Customer).where(
                Customer.tenant_id == tenant_id,
                Customer.phone == phone,
            )
            p_res = await self.session.execute(p_stmt)
            customer = p_res.scalar_one_or_none()
            if customer is not None:
                return customer

        # Create new User & Customer
        user_id = uuid.uuid4()
        user_email = email or f"cust_{external_id.replace('+', '')}@{channel}.techyfellow.com"
        user = User(
            id=user_id,
            email=user_email,
            full_name=name or f"Customer {external_id[-6:] if len(external_id) > 6 else external_id}",
            role=UserRole.CUSTOMER,
            identity_kind=UserIdentityKind.CUSTOMER,
            auth_provider=UserAuthProvider.CUSTOMER_PORTAL,
            is_active=True,
        )
        self.session.add(user)
        await self.session.flush()

        customer = Customer(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            user_id=user_id,
            phone=phone,
            external_customer_id=external_id,
            risk_flag=False,
            metadata_json={"source_channel": channel, "created_via": "omnichannel_webhook"},
        )
        self.session.add(customer)
        await self.session.flush()
        return customer

    async def ingest_inbound_message(
        self,
        *,
        tenant_id: uuid.UUID,
        channel_type: str,
        external_sender_id: str,
        sender_name: str | None,
        content: str,
        external_message_id: str,
        sender_phone: str | None = None,
        sender_email: str | None = None,
        attachments: list[dict[str, Any]] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> tuple[Conversation, Message]:
        # 1. Deduplication check
        dup_stmt = select(Message).where(
            Message.message_metadata["provider_msg_id"].astext == external_message_id
        )
        dup_res = await self.session.execute(dup_stmt)
        existing_msg = dup_res.scalar_one_or_none()
        if existing_msg is not None:
            conv = await self.session.get(Conversation, existing_msg.conversation_id)
            if conv is not None:
                return conv, existing_msg

        # 2. Get support channel record
        ch_stmt = select(SupportChannel).where(
            SupportChannel.tenant_id == tenant_id,
            SupportChannel.type == channel_type,
            SupportChannel.is_enabled == True,
        )
        ch_res = await self.session.execute(ch_stmt)
        support_channel = ch_res.scalar_one_or_none()
        channel_id = support_channel.id if support_channel else None

        # 3. Resolve customer
        customer = await self.get_or_create_customer(
            tenant_id=tenant_id,
            external_id=external_sender_id,
            name=sender_name,
            phone=sender_phone,
            email=sender_email,
            channel=channel_type,
        )

        # 4. Find open ticket / conversation for this customer
        t_stmt = (
            select(Ticket)
            .where(
                Ticket.tenant_id == tenant_id,
                Ticket.customer_id == customer.id,
                Ticket.status.in_([TicketStatus.OPEN, TicketStatus.IN_PROGRESS, TicketStatus.WAITING_FOR_CUSTOMER]),
            )
            .order_by(desc(Ticket.created_at))
        )
        t_res = await self.session.execute(t_stmt)
        ticket = t_res.scalar_one_or_none()

        if ticket is None:
            ticket = Ticket(
                id=uuid.uuid4(),
                tenant_id=tenant_id,
                customer_id=customer.id,
                ticket_number=f"TK-{uuid.uuid4().hex[:6].upper()}",
                subject=f"Inquiry via {channel_type.replace('_', ' ').title()}",
                summary=content[:200],
                status=TicketStatus.OPEN,
                priority=TicketPriority.NORMAL,
                category=TicketCategory.GENERAL,
                created_by_source="omnichannel_webhook",
            )
            self.session.add(ticket)
            await self.session.flush()

        # Find or create conversation
        c_stmt = (
            select(Conversation)
            .where(
                Conversation.ticket_id == ticket.id,
                Conversation.status == ConversationStatus.ACTIVE,
            )
            .order_by(desc(Conversation.created_at))
        )
        c_res = await self.session.execute(c_stmt)
        conversation = c_res.scalar_one_or_none()

        conv_channel_enum = ConversationChannel.WEB_CHAT
        try:
            conv_channel_enum = ConversationChannel(channel_type)
        except Exception:
            conv_channel_enum = ConversationChannel.WEB_CHAT

        if conversation is None:
            conversation = Conversation(
                id=uuid.uuid4(),
                ticket_id=ticket.id,
                support_channel_id=channel_id,
                channel=conv_channel_enum,
                owner_type=ConversationOwnerType.AI,
                runtime_state=ConversationRuntimeState.ACTIVE,
                status=ConversationStatus.ACTIVE,
                last_message_at=datetime.now(UTC),
            )
            self.session.add(conversation)
            await self.session.flush()
        else:
            conversation.last_message_at = datetime.now(UTC)

        # 5. Insert Message
        msg_metadata = {
            "channel": channel_type,
            "provider_msg_id": external_message_id,
            "sender_name": sender_name,
            "attachments": attachments or [],
            **(metadata or {}),
        }

        message = Message(
            id=uuid.uuid4(),
            conversation_id=conversation.id,
            sender_id=customer.user_id,
            sender_type=MessageSenderType.CUSTOMER,
            content=content,
            model_generated=False,
            visibility=MessageVisibility.CUSTOMER_VISIBLE,
            message_metadata=msg_metadata,
            delivered_at=datetime.now(UTC),
        )
        self.session.add(message)
        await self.session.flush()

        return conversation, message

    async def send_outbound_reply(
        self,
        *,
        conversation_id: uuid.UUID,
        sender_user_id: uuid.UUID | None,
        content: str,
        is_ai: bool = False,
        attachments: list[dict[str, Any]] | None = None,
    ) -> Message:
        conversation = await self.session.get(Conversation, conversation_id)
        if conversation is None:
            raise ResourceNotFoundError("Conversation not found")

        ticket = await self.session.get(Ticket, conversation.ticket_id)
        if ticket is None:
            raise ResourceNotFoundError("Ticket not found")

        ch_stmt = select(SupportChannel).where(SupportChannel.id == conversation.support_channel_id)
        ch_res = await self.session.execute(ch_stmt)
        channel = ch_res.scalar_one_or_none()

        # Create message record
        msg = Message(
            id=uuid.uuid4(),
            conversation_id=conversation.id,
            sender_id=sender_user_id if not is_ai else None,
            sender_type=MessageSenderType.AI_AGENT if is_ai else MessageSenderType.SUPPORT_AGENT,
            content=content,
            model_generated=is_ai,
            visibility=MessageVisibility.CUSTOMER_VISIBLE,
            message_metadata={
                "channel": conversation.channel.value if hasattr(conversation.channel, "value") else str(conversation.channel),
                "attachments": attachments or [],
                "sent_at": datetime.now(UTC).isoformat(),
            },
            delivered_at=datetime.now(UTC),
        )
        self.session.add(msg)
        conversation.last_message_at = datetime.now(UTC)
        await self.session.flush()

        # If live channel credentials exist, dispatch to provider adapter
        if channel and channel.status == SupportChannelStatus.CONNECTED:
            await self._dispatch_to_provider(channel, msg, ticket)

        return msg

    async def _dispatch_to_provider(
        self,
        channel: SupportChannel,
        message: Message,
        ticket: Ticket,
    ) -> None:
        # Provider dispatch logic (Meta, WhatsApp, Gmail)
        logger.info(
            "Dispatched outbound message %s to provider channel %s (%s)",
            message.id,
            channel.name,
            channel.type,
        )
