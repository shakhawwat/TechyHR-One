import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authorization import (
    authorization_exception,
    ensure_support_message_access,
    ensure_ticket_read_access,
)
from app.core.database import get_db_session
from app.core.exceptions import ResourceNotFoundError
from app.core.tenant_context import TenantAuthContext
from app.models.message import MessageSenderType, MessageVisibility
from app.models.message import Message
from app.models.tenant import TenantMembershipRole
from app.schemas.message import MessageCreate, MessageRead
from app.services.conversation import ConversationService
from app.services.customer import CustomerService
from app.services.message import MessageService
from app.services.ticket import TicketService


router = APIRouter(
    prefix="/messages",
    tags=["Messages"],
)

DatabaseSession = Annotated[
    AsyncSession,
    Depends(get_db_session),
]


async def resolve_message_context(
    *,
    conversation_id: uuid.UUID,
    session: AsyncSession,
    tenant_id: uuid.UUID,
):
    conversation = await ConversationService(
        session,
    ).get_conversation_for_tenant(
        conversation_id=conversation_id,
        tenant_id=tenant_id,
    )

    ticket = await TicketService(session).get_ticket_for_tenant(
        ticket_id=conversation.ticket_id,
        tenant_id=tenant_id,
    )

    customer = await CustomerService(session).get_customer(
        ticket.customer_id,
    )

    return conversation, ticket, customer


def customer_safe_message_read(message: Message) -> MessageRead:
    return MessageRead(
        id=message.id,
        created_at=message.created_at,
        updated_at=message.updated_at,
        conversation_id=message.conversation_id,
        sender_id=message.sender_id,
        sender_type=message.sender_type,
        visibility=message.visibility,
        content=message.content,
        redacted_content=None,
        model_generated=False,
        delivered_at=message.delivered_at,
        read_at=message.read_at,
        message_metadata={},
        attachments=[
            attachment
            for attachment in message.attachments
        ],
    )


def ensure_customer_message_visible(
    *,
    message: Message,
    current_user,
    customer,
    role: TenantMembershipRole,
) -> None:
    if role != TenantMembershipRole.CUSTOMER:
        return

    if customer.user_id != current_user.id:
        raise ResourceNotFoundError("Message not found.")

    if message.visibility != MessageVisibility.CUSTOMER_VISIBLE:
        raise ResourceNotFoundError("Message not found.")


@router.post(
    "",
    response_model=MessageRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_message(
    payload: MessageCreate,
    session: DatabaseSession,
    auth_context: TenantAuthContext,
) -> MessageRead:
    current_user = auth_context.user
    _, ticket, customer = await resolve_message_context(
        conversation_id=payload.conversation_id,
        session=session,
        tenant_id=auth_context.tenant.id,
    )

    ensure_ticket_read_access(
        current_user,
        customer,
        role=auth_context.role,
    )

    if auth_context.role == TenantMembershipRole.CUSTOMER:
        if payload.sender_type != MessageSenderType.CUSTOMER:
            raise authorization_exception(
                "Customers can send only customer messages.",
            )

        if (
            payload.sender_id is not None
            and payload.sender_id != current_user.id
        ):
            raise authorization_exception(
                "You cannot send a message as another user.",
            )

        secured_payload = payload.model_copy(
            update={
                "sender_id": current_user.id,
                "sender_type": MessageSenderType.CUSTOMER,
                "visibility": MessageVisibility.CUSTOMER_VISIBLE,
                "model_generated": False,
            }
        )

    elif payload.sender_type == MessageSenderType.SUPPORT_AGENT:
        if auth_context.role not in {
            TenantMembershipRole.SUPPORT_AGENT,
            TenantMembershipRole.SUPERVISOR,
            TenantMembershipRole.ADMINISTRATOR,
        }:
            raise authorization_exception(
                "Only tenant staff can create support messages.",
            )

        ensure_support_message_access(
            current_user,
            ticket,
            role=auth_context.role,
        )

        if (
            payload.sender_id is not None
            and payload.sender_id != current_user.id
        ):
            raise authorization_exception(
                "You cannot send a message as another user.",
            )

        secured_payload = payload.model_copy(
            update={
                "sender_id": current_user.id,
                "sender_type": MessageSenderType.SUPPORT_AGENT,
                "visibility": MessageVisibility.CUSTOMER_VISIBLE,
                "model_generated": False,
            }
        )

    elif payload.sender_type in {
        MessageSenderType.AI_AGENT,
        MessageSenderType.SYSTEM,
    }:
        if auth_context.role not in {
            TenantMembershipRole.SUPERVISOR,
            TenantMembershipRole.ADMINISTRATOR,
        }:
            raise authorization_exception(
                "Only a supervisor or administrator can create "
                "AI or system messages.",
            )

        if payload.sender_id is not None:
            raise authorization_exception(
                "AI and system messages cannot use a human sender ID.",
            )

        secured_payload = payload.model_copy(
            update={
                "sender_id": None,
                "visibility": payload.visibility,
            }
        )

    else:
        raise authorization_exception(
            "The selected message sender type is not permitted.",
        )

    message = await MessageService(session).create_message(
        secured_payload,
        sender_role=auth_context.role,
    )

    return MessageRead.model_validate(message)


@router.get(
    "/conversation/{conversation_id}",
    response_model=list[MessageRead],
)
async def list_conversation_messages(
    conversation_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantAuthContext,
) -> list[MessageRead]:
    current_user = auth_context.user
    _, _, customer = await resolve_message_context(
        conversation_id=conversation_id,
        session=session,
        tenant_id=auth_context.tenant.id,
    )

    if (
        auth_context.role == TenantMembershipRole.CUSTOMER
        and customer.user_id != current_user.id
    ):
        raise ResourceNotFoundError("Conversation not found.")

    ensure_ticket_read_access(
        current_user,
        customer,
        role=auth_context.role,
    )

    messages = await MessageService(
        session,
    ).list_conversation_messages(
        conversation_id,
        visibility=(
            MessageVisibility.CUSTOMER_VISIBLE
            if auth_context.role == TenantMembershipRole.CUSTOMER
            else None
        ),
    )

    if auth_context.role == TenantMembershipRole.CUSTOMER:
        return [
            customer_safe_message_read(message)
            for message in messages
        ]

    return [
        MessageRead.model_validate(message)
        for message in messages
    ]


@router.get(
    "/{message_id}",
    response_model=MessageRead,
)
async def get_message(
    message_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantAuthContext,
) -> MessageRead:
    current_user = auth_context.user
    service = MessageService(session)
    message = await service.get_message(message_id)

    _, _, customer = await resolve_message_context(
        conversation_id=message.conversation_id,
        session=session,
        tenant_id=auth_context.tenant.id,
    )

    ensure_customer_message_visible(
        message=message,
        current_user=current_user,
        customer=customer,
        role=auth_context.role,
    )

    ensure_ticket_read_access(
        current_user,
        customer,
        role=auth_context.role,
    )

    if auth_context.role == TenantMembershipRole.CUSTOMER:
        return customer_safe_message_read(message)

    return MessageRead.model_validate(message)
