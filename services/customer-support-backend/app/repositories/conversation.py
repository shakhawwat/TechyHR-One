import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.conversation import Conversation
from app.models.ticket import Ticket


class ConversationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_id(
        self,
        conversation_id: uuid.UUID,
    ) -> Conversation | None:
        statement = (
            select(Conversation)
            .options(selectinload(Conversation.messages).selectinload(Conversation.messages.property.mapper.class_.attachments))
            .where(Conversation.id == conversation_id)
        )

        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def get_by_id_for_tenant(
        self,
        *,
        conversation_id: uuid.UUID,
        tenant_id: uuid.UUID,
    ) -> Conversation | None:
        statement = (
            select(Conversation)
            .join(Ticket, Conversation.ticket_id == Ticket.id)
            .options(
                selectinload(Conversation.messages).selectinload(
                    Conversation.messages.property.mapper.class_.attachments
                )
            )
            .where(
                Conversation.id == conversation_id,
                Ticket.tenant_id == tenant_id,
            )
        )

        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def list_by_ticket(
        self,
        ticket_id: uuid.UUID,
    ) -> list[Conversation]:
        statement = (
            select(Conversation)
            .options(selectinload(Conversation.messages).selectinload(Conversation.messages.property.mapper.class_.attachments))
            .where(Conversation.ticket_id == ticket_id)
            .order_by(Conversation.created_at.asc())
        )

        result = await self.session.execute(statement)
        return list(result.scalars().unique().all())

    async def list_by_ticket_for_tenant(
        self,
        *,
        ticket_id: uuid.UUID,
        tenant_id: uuid.UUID,
    ) -> list[Conversation]:
        statement = (
            select(Conversation)
            .join(Ticket, Conversation.ticket_id == Ticket.id)
            .options(
                selectinload(Conversation.messages).selectinload(
                    Conversation.messages.property.mapper.class_.attachments
                )
            )
            .where(
                Conversation.ticket_id == ticket_id,
                Ticket.tenant_id == tenant_id,
            )
            .order_by(Conversation.created_at.asc())
        )

        result = await self.session.execute(statement)
        return list(result.scalars().unique().all())

    async def create(
        self,
        *,
        ticket_id: uuid.UUID,
        channel: object,
        support_channel_id: uuid.UUID | None = None,
    ) -> Conversation:
        conversation = Conversation(
            ticket_id=ticket_id,
            channel=channel,
            support_channel_id=support_channel_id,
        )

        self.session.add(conversation)
        await self.session.flush()

        return conversation
