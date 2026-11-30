import uuid
import logging
from datetime import datetime, timezone

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    BusinessRuleError,
    ResourceConflictError,
    ResourceNotFoundError,
)
from app.models.message import Message, MessageSenderType, MessageVisibility
from app.models.tenant import TenantMembershipRole
from app.models.user import User, UserRole
from app.repositories.conversation import ConversationRepository
from app.repositories.customer import CustomerRepository
from app.repositories.message import MessageRepository
from app.repositories.ticket import TicketRepository
from app.repositories.user import UserRepository
from app.schemas.message import MessageCreate
from app.services.ticket_lifecycle import TicketLifecycleService
from app.services.ticket_summary import TicketSummaryService


logger = logging.getLogger(__name__)


class MessageService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repository = MessageRepository(session)
        self.conversation_repository = ConversationRepository(session)
        self.ticket_repository = TicketRepository(session)
        self.customer_repository = CustomerRepository(session)
        self.user_repository = UserRepository(session)

    async def get_message(
        self,
        message_id: uuid.UUID,
    ) -> Message:
        message = await self.repository.get_by_id(message_id)

        if message is None:
            raise ResourceNotFoundError("Message not found.")

        return message

    async def list_conversation_messages(
        self,
        conversation_id: uuid.UUID,
        *,
        visibility: MessageVisibility | None = None,
    ) -> list[Message]:
        conversation = await self.conversation_repository.get_by_id(
            conversation_id,
        )

        if conversation is None:
            raise ResourceNotFoundError("Conversation not found.")

        return await self.repository.list_by_conversation(
            conversation_id,
            visibility=visibility,
        )

    async def get_sender(
        self,
        sender_id: uuid.UUID,
    ) -> User:
        sender = await self.user_repository.get_by_id(sender_id)

        if sender is None:
            raise ResourceNotFoundError("Sender not found.")

        if not sender.is_active:
            raise BusinessRuleError(
                "Inactive users cannot send messages.",
            )

        return sender

    async def validate_customer_sender(
        self,
        *,
        conversation_id: uuid.UUID,
        sender: User,
        sender_role: TenantMembershipRole | None = None,
    ) -> None:
        conversation = await self.conversation_repository.get_by_id(
            conversation_id,
        )

        if conversation is None:
            raise ResourceNotFoundError("Conversation not found.")

        ticket = await self.ticket_repository.get_by_id(
            conversation.ticket_id,
        )

        if ticket is None:
            raise ResourceNotFoundError("Ticket not found.")

        customer = await self.customer_repository.get_by_id(
            ticket.customer_id,
        )

        if customer is None:
            raise ResourceNotFoundError("Customer not found.")

        is_customer = (
            sender_role == TenantMembershipRole.CUSTOMER
            if sender_role is not None
            else sender.role == UserRole.CUSTOMER
        )
        if not is_customer:
            raise BusinessRuleError(
                "Customer messages must be sent by a customer user.",
            )

        if customer.user_id != sender.id:
            raise BusinessRuleError(
                "The sender does not own this support ticket.",
            )

    @staticmethod
    def validate_support_sender(
        sender: User,
        sender_role: TenantMembershipRole | None = None,
    ) -> None:
        is_staff = (
            sender_role
            in {
                TenantMembershipRole.SUPPORT_AGENT,
                TenantMembershipRole.SUPERVISOR,
                TenantMembershipRole.ADMINISTRATOR,
            }
            if sender_role is not None
            else sender.role
            in {
                UserRole.SUPPORT_AGENT,
                UserRole.SUPERVISOR,
                UserRole.ADMINISTRATOR,
            }
        )
        if not is_staff:
            raise BusinessRuleError(
                "Support messages must be sent by a support agent, "
                "supervisor, or administrator.",
            )

    async def validate_sender(
        self,
        payload: MessageCreate,
        *,
        sender_role: TenantMembershipRole | None = None,
    ) -> None:
        if payload.sender_type in {
            MessageSenderType.AI_AGENT,
            MessageSenderType.SYSTEM,
        }:
            if payload.sender_id is not None:
                raise BusinessRuleError(
                    "AI and system messages cannot use a human sender ID.",
                )

            return

        if payload.sender_id is None:
            raise BusinessRuleError(
                "Human messages require a sender ID.",
            )

        sender = await self.get_sender(payload.sender_id)

        if payload.sender_type == MessageSenderType.CUSTOMER:
            await self.validate_customer_sender(
                conversation_id=payload.conversation_id,
                sender=sender,
                sender_role=sender_role,
            )
            return

        if payload.sender_type == MessageSenderType.SUPPORT_AGENT:
            self.validate_support_sender(sender, sender_role)
            return

        raise BusinessRuleError("Unsupported message sender type.")

    @staticmethod
    def validate_attachment_storage_scope(
        *,
        storage_key: str,
        ticket_tenant_id: uuid.UUID,
    ) -> None:
        tenant_prefix = "tenants/"
        if not storage_key.startswith(tenant_prefix):
            return

        expected_prefix = f"{tenant_prefix}{ticket_tenant_id}/"
        if storage_key.startswith(expected_prefix):
            return

        raise BusinessRuleError(
            "Attachment storage key does not belong to this tenant.",
        )

    async def create_message(
        self,
        payload: MessageCreate,
        commit: bool = True,
        *,
        sender_role: TenantMembershipRole | None = None,
    ) -> Message:
        conversation = await self.conversation_repository.get_by_id(
            payload.conversation_id,
        )

        if conversation is None:
            raise ResourceNotFoundError("Conversation not found.")

        await self.validate_sender(payload, sender_role=sender_role)
        ticket = await self.ticket_repository.get_by_id(
            conversation.ticket_id
        )
        if ticket is None:
            raise ResourceNotFoundError("Ticket not found.")

        for attachment in payload.attachments:
            self.validate_attachment_storage_scope(
                storage_key=attachment.storage_key,
                ticket_tenant_id=ticket.tenant_id,
            )

        if (
            payload.sender_type == MessageSenderType.AI_AGENT
            and not payload.model_generated
        ):
            raise BusinessRuleError(
                "AI agent messages must be marked as model generated.",
            )

        created_at = datetime.now(timezone.utc)
        if (
            payload.sender_type == MessageSenderType.SUPPORT_AGENT
            and payload.visibility == MessageVisibility.CUSTOMER_VISIBLE
        ):
            if ticket.first_response_at is None:
                ticket.first_response_at = created_at

        message = await self.repository.create(
            conversation=conversation,
            sender_id=payload.sender_id,
            sender_type=payload.sender_type,
            visibility=payload.visibility,
            content=payload.content,
            redacted_content=payload.redacted_content,
            model_generated=payload.model_generated,
            message_metadata=payload.message_metadata,
            created_at=created_at,
            attachments=[a.model_dump() for a in payload.attachments],
        )

        try:
            if commit:
                await self.session.commit()
            else:
                await self.session.flush()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ResourceConflictError(
                "Message conflicts with existing data.",
            ) from exc

        await self.session.refresh(message, ["attachments"])

        lifecycle_changed = False
        if payload.sender_type == MessageSenderType.CUSTOMER:
            try:
                lifecycle_result = await TicketLifecycleService(
                    self.session
                ).handle_customer_message(
                    ticket_id=conversation.ticket_id,
                    actor_user_id=payload.sender_id,
                )
                lifecycle_changed = lifecycle_result.changed
            except Exception:
                await self.session.rollback()

        if not lifecycle_changed:
            try:
                await TicketSummaryService(
                    self.session
                ).safe_refresh_after_mutation(
                    conversation.ticket_id,
                    reason=f"{payload.sender_type.value}_message_created",
                )
            except Exception:
                logger.exception(
                    "Ticket summary refresh failed after message creation."
                )
        if commit:
            await self.session.commit()

        return message
