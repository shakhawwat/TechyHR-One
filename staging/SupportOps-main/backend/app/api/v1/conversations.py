import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authorization import (
    ensure_ticket_read_access,
    ensure_ticket_update_access,
)
from app.core.database import get_db_session
from app.core.tenant_context import TenantAuthContext, TenantSupervisorContext
from app.schemas.conversation import (
    ConversationCreate,
    ConversationRead,
    ConversationTransitionRead,
    ConversationUpdate,
)
from app.services.conversation import ConversationService
from app.services.conversation_runtime import ConversationRuntimeService
from app.services.customer import CustomerService
from app.services.ticket import TicketService


router = APIRouter(
    prefix="/conversations",
    tags=["Conversations"],
)

DatabaseSession = Annotated[
    AsyncSession,
    Depends(get_db_session),
]


@router.post(
    "",
    response_model=ConversationRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_conversation(
    payload: ConversationCreate,
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
) -> ConversationRead:
    await TicketService(session).get_ticket_for_tenant(
        ticket_id=payload.ticket_id,
        tenant_id=auth_context.tenant.id,
    )
    conversation = await ConversationService(
        session,
    ).create_conversation(payload)

    return ConversationRead.model_validate(conversation)


@router.get(
    "/ticket/{ticket_id}",
    response_model=list[ConversationRead],
)
async def list_ticket_conversations(
    ticket_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantAuthContext,
) -> list[ConversationRead]:
    current_user = auth_context.user
    ticket_service = TicketService(session)
    ticket = await ticket_service.get_ticket_for_tenant(
        ticket_id=ticket_id,
        tenant_id=auth_context.tenant.id,
    )

    customer = await CustomerService(session).get_customer(
        ticket.customer_id,
    )

    ensure_ticket_read_access(
        current_user,
        customer,
        role=auth_context.role,
    )

    conversations = await ConversationService(
        session,
    ).list_ticket_conversations_for_tenant(
        ticket_id=ticket_id,
        tenant_id=auth_context.tenant.id,
    )

    return [
        ConversationRead.model_validate(conversation)
        for conversation in conversations
    ]


@router.get(
    "/{conversation_id}",
    response_model=ConversationRead,
)
async def get_conversation(
    conversation_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantAuthContext,
) -> ConversationRead:
    service = ConversationService(session)

    conversation = await service.get_conversation_for_tenant(
        conversation_id=conversation_id,
        tenant_id=auth_context.tenant.id,
    )

    ticket = await TicketService(session).get_ticket_for_tenant(
        ticket_id=conversation.ticket_id,
        tenant_id=auth_context.tenant.id,
    )

    customer = await CustomerService(session).get_customer(
        ticket.customer_id,
    )

    ensure_ticket_read_access(
        auth_context.user,
        customer,
        role=auth_context.role,
    )

    return ConversationRead.model_validate(conversation)


@router.patch(
    "/{conversation_id}",
    response_model=ConversationRead,
)
async def update_conversation(
    conversation_id: uuid.UUID,
    payload: ConversationUpdate,
    session: DatabaseSession,
    auth_context: TenantAuthContext,
) -> ConversationRead:
    service = ConversationService(session)

    conversation = await service.get_conversation_for_tenant(
        conversation_id=conversation_id,
        tenant_id=auth_context.tenant.id,
    )

    ticket = await TicketService(session).get_ticket_for_tenant(
        ticket_id=conversation.ticket_id,
        tenant_id=auth_context.tenant.id,
    )

    ensure_ticket_update_access(
        auth_context.user,
        ticket,
        role=auth_context.role,
        assigning_ticket=False,
    )

    updated_conversation = await service.update_conversation(
        conversation_id,
        payload,
        tenant_id=auth_context.tenant.id,
    )

    return ConversationRead.model_validate(updated_conversation)


@router.post(
    "/{conversation_id}/take-over",
    response_model=ConversationTransitionRead,
)
async def take_over_conversation(
    conversation_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantAuthContext,
) -> ConversationTransitionRead:
    return await ConversationRuntimeService(
        session,
    ).take_over(
        conversation_id=conversation_id,
        tenant=auth_context.tenant,
        actor=auth_context.user,
        actor_role=auth_context.role,
    )


@router.post(
    "/{conversation_id}/hand-back-to-ai",
    response_model=ConversationTransitionRead,
)
async def hand_back_conversation_to_ai(
    conversation_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantAuthContext,
) -> ConversationTransitionRead:
    return await ConversationRuntimeService(
        session,
    ).hand_back_to_ai(
        conversation_id=conversation_id,
        tenant=auth_context.tenant,
        actor=auth_context.user,
        actor_role=auth_context.role,
    )
