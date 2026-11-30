import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    BusinessRuleError,
    ResourceConflictError,
    ResourceNotFoundError,
)
from app.models.conversation import Conversation
from app.models.support_channel import SupportChannel
from app.repositories.conversation import ConversationRepository
from app.repositories.ticket import TicketRepository
from app.schemas.conversation import (
    ConversationCreate,
    ConversationUpdate,
)


class ConversationService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repository = ConversationRepository(session)
        self.ticket_repository = TicketRepository(session)

    async def create_conversation(
        self,
        payload: ConversationCreate,
        commit: bool = True,
    ) -> Conversation:
        ticket = await self.ticket_repository.get_by_id(
            payload.ticket_id,
        )

        if ticket is None:
            raise ResourceNotFoundError("Ticket not found.")

        if payload.support_channel_id is not None:
            support_channel = await self.session.get(
                SupportChannel,
                payload.support_channel_id,
            )
            if (
                support_channel is None
                or support_channel.tenant_id != ticket.tenant_id
            ):
                raise BusinessRuleError(
                    "Support channel must belong to the ticket tenant."
                )

        conversation = await self.repository.create(
            ticket_id=payload.ticket_id,
            channel=payload.channel,
            support_channel_id=payload.support_channel_id,
        )

        try:
            if commit:
                await self.session.commit()
            else:
                await self.session.flush()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ResourceConflictError(
                "Conversation conflicts with existing data.",
            ) from exc

        created_conversation = await self.repository.get_by_id(
            conversation.id,
        )

        if created_conversation is None:
            raise ResourceNotFoundError("Conversation not found.")

        return created_conversation

    async def get_conversation(
        self,
        conversation_id: uuid.UUID,
    ) -> Conversation:
        conversation = await self.repository.get_by_id(
            conversation_id,
        )

        if conversation is None:
            raise ResourceNotFoundError("Conversation not found.")

        return conversation

    async def get_conversation_for_tenant(
        self,
        *,
        conversation_id: uuid.UUID,
        tenant_id: uuid.UUID,
    ) -> Conversation:
        conversation = await self.repository.get_by_id_for_tenant(
            conversation_id=conversation_id,
            tenant_id=tenant_id,
        )

        if conversation is None:
            raise ResourceNotFoundError("Conversation not found.")

        return conversation

    async def list_ticket_conversations(
        self,
        ticket_id: uuid.UUID,
    ) -> list[Conversation]:
        ticket = await self.ticket_repository.get_by_id(ticket_id)

        if ticket is None:
            raise ResourceNotFoundError("Ticket not found.")

        return await self.repository.list_by_ticket(ticket_id)

    async def list_ticket_conversations_for_tenant(
        self,
        *,
        ticket_id: uuid.UUID,
        tenant_id: uuid.UUID,
    ) -> list[Conversation]:
        ticket = await self.ticket_repository.get_by_id_for_tenant(
            ticket_id=ticket_id,
            tenant_id=tenant_id,
        )

        if ticket is None:
            raise ResourceNotFoundError("Ticket not found.")

        return await self.repository.list_by_ticket_for_tenant(
            ticket_id=ticket_id,
            tenant_id=tenant_id,
        )

    async def update_conversation(
        self,
        conversation_id: uuid.UUID,
        payload: ConversationUpdate,
        *,
        tenant_id: uuid.UUID | None = None,
    ) -> Conversation:
        conversation = (
            await self.get_conversation_for_tenant(
                conversation_id=conversation_id,
                tenant_id=tenant_id,
            )
            if tenant_id is not None
            else await self.get_conversation(
                conversation_id,
            )
        )

        if payload.status is not None:
            conversation.status = payload.status

        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ResourceConflictError(
                "Conversation update conflicts with existing data.",
            ) from exc

        updated_conversation = (
            await self.repository.get_by_id_for_tenant(
                conversation_id=conversation.id,
                tenant_id=tenant_id,
            )
            if tenant_id is not None
            else await self.repository.get_by_id(
                conversation.id,
            )
        )

        if updated_conversation is None:
            raise ResourceNotFoundError("Conversation not found.")

        return updated_conversation
