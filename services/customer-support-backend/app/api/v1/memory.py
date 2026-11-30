import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authorization import (
    ensure_ticket_read_access,
)
from app.core.database import get_db_session
from app.core.tenant_context import TenantStaffContext, TenantSupervisorContext
from app.models.customer import Customer
from app.models.memory_generation_event import MemoryGenerationEvent
from app.schemas.memory import (
    ConversationSummaryHistoryRead,
    ConversationSummaryRead,
    CustomerSupportMemoryRead,
    MemoryExtractionResultRead,
    MemoryGenerationEventRead,
    MemoryInvalidationRequest,
    RecentResolutionRead,
    RelatedTicketRead,
    SummaryGenerationResultRead,
    SummaryInvalidationRequest,
    SupportContextRead,
    UnresolvedTicketRead,
)
from app.services.conversation import ConversationService
from app.services.conversation_memory import ConversationMemoryService
from app.services.customer import CustomerService
from app.services.customer_memory import CustomerMemoryService
from app.services.support_context import SupportContextService
from app.services.ticket import TicketService


router = APIRouter(prefix="/memory", tags=["Memory"])

DatabaseSession = Annotated[
    AsyncSession,
    Depends(get_db_session),
]


async def ensure_ticket_memory_access(
    *,
    ticket_id: uuid.UUID,
    session: AsyncSession,
    current_user,
    tenant_id: uuid.UUID,
    role,
) -> None:
    ticket = await TicketService(session).get_ticket_for_tenant(
        ticket_id=ticket_id,
        tenant_id=tenant_id,
    )
    customer = await CustomerService(session).get_customer_for_tenant(
        customer_id=ticket.customer_id,
        tenant_id=tenant_id,
    )
    ensure_ticket_read_access(current_user, customer, role=role)


@router.get(
    "/tickets/{ticket_id}/context",
    response_model=SupportContextRead,
)
async def get_ticket_context(
    ticket_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> SupportContextRead:
    await ensure_ticket_memory_access(
        ticket_id=ticket_id,
        session=session,
        current_user=auth_context.user,
        tenant_id=auth_context.tenant.id,
        role=auth_context.role,
    )
    context = await SupportContextService(session).build_ticket_context(ticket_id)
    return SupportContextRead.model_validate(context)


@router.get(
    "/conversations/{conversation_id}/summary",
    response_model=ConversationSummaryRead,
)
async def get_current_summary(
    conversation_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> ConversationSummaryRead:
    await ConversationService(session).get_conversation_for_tenant(
        conversation_id=conversation_id,
        tenant_id=auth_context.tenant.id,
    )
    summary = await ConversationMemoryService(session).get_current_summary(
        conversation_id
    )
    return ConversationSummaryRead.model_validate(summary)


@router.post(
    "/conversations/{conversation_id}/summary/generate",
    response_model=SummaryGenerationResultRead,
    status_code=status.HTTP_201_CREATED,
)
async def generate_summary(
    conversation_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> SummaryGenerationResultRead:
    await ConversationService(session).get_conversation_for_tenant(
        conversation_id=conversation_id,
        tenant_id=auth_context.tenant.id,
    )
    summary = await ConversationMemoryService(session).generate_summary(
        conversation_id=conversation_id,
        force=True,
    )
    return SummaryGenerationResultRead(
        summary=ConversationSummaryRead.model_validate(summary)
    )


@router.post(
    "/conversations/{conversation_id}/summary/refresh",
    response_model=SummaryGenerationResultRead,
)
async def refresh_summary(
    conversation_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> SummaryGenerationResultRead:
    await ConversationService(session).get_conversation_for_tenant(
        conversation_id=conversation_id,
        tenant_id=auth_context.tenant.id,
    )
    summary = await ConversationMemoryService(session).refresh_summary(
        conversation_id
    )
    return SummaryGenerationResultRead(
        summary=ConversationSummaryRead.model_validate(summary)
    )


@router.get(
    "/conversations/{conversation_id}/summary/history",
    response_model=ConversationSummaryHistoryRead,
)
async def summary_history(
    conversation_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> ConversationSummaryHistoryRead:
    await ConversationService(session).get_conversation_for_tenant(
        conversation_id=conversation_id,
        tenant_id=auth_context.tenant.id,
    )
    summaries = await ConversationMemoryService(session).list_summary_history(
        conversation_id
    )
    return ConversationSummaryHistoryRead(
        summaries=[
            ConversationSummaryRead.model_validate(summary)
            for summary in summaries
        ]
    )


@router.post(
    "/conversations/{conversation_id}/summary/invalidate",
    response_model=ConversationSummaryRead,
)
async def invalidate_summary(
    conversation_id: uuid.UUID,
    payload: SummaryInvalidationRequest,
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
) -> ConversationSummaryRead:
    await ConversationService(session).get_conversation_for_tenant(
        conversation_id=conversation_id,
        tenant_id=auth_context.tenant.id,
    )
    summary = await ConversationMemoryService(session).invalidate_summary(
        conversation_id=conversation_id,
        reason=payload.reason,
    )
    return ConversationSummaryRead.model_validate(summary)


@router.get(
    "/customers/{customer_id}",
    response_model=list[CustomerSupportMemoryRead],
)
async def list_customer_memories(
    customer_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
) -> list[CustomerSupportMemoryRead]:
    await CustomerService(session).get_customer_for_tenant(
        customer_id=customer_id,
        tenant_id=auth_context.tenant.id,
    )
    memories = await CustomerMemoryService(session).list_customer_memories(
        customer_id
    )
    return [CustomerSupportMemoryRead.model_validate(memory) for memory in memories]


@router.post(
    "/customers/{customer_id}/extract",
    response_model=MemoryExtractionResultRead,
)
async def extract_customer_memory(
    customer_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
) -> MemoryExtractionResultRead:
    await CustomerService(session).get_customer_for_tenant(
        customer_id=customer_id,
        tenant_id=auth_context.tenant.id,
    )
    result = await CustomerMemoryService(session).extract_memories(customer_id)
    return MemoryExtractionResultRead(
        memories_created=result.memories_created,
        memories_invalidated=result.memories_invalidated,
        redactions_applied=result.redactions_applied,
    )


@router.post(
    "/customers/{customer_id}/memories/{memory_id}/invalidate",
    response_model=CustomerSupportMemoryRead,
)
async def invalidate_customer_memory(
    customer_id: uuid.UUID,
    memory_id: uuid.UUID,
    payload: MemoryInvalidationRequest,
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
) -> CustomerSupportMemoryRead:
    await CustomerService(session).get_customer_for_tenant(
        customer_id=customer_id,
        tenant_id=auth_context.tenant.id,
    )
    memory = await CustomerMemoryService(session).invalidate_memory(
        customer_id=customer_id,
        memory_id=memory_id,
        reason=payload.reason,
    )
    return CustomerSupportMemoryRead.model_validate(memory)


@router.get(
    "/tickets/{ticket_id}/related",
    response_model=list[RelatedTicketRead],
)
async def related_tickets(
    ticket_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> list[RelatedTicketRead]:
    await ensure_ticket_memory_access(
        ticket_id=ticket_id,
        session=session,
        current_user=auth_context.user,
        tenant_id=auth_context.tenant.id,
        role=auth_context.role,
    )
    tickets = await SupportContextService(session).related_tickets(ticket_id)
    return [RelatedTicketRead.model_validate(ticket) for ticket in tickets]


@router.get(
    "/customers/{customer_id}/unresolved",
    response_model=list[UnresolvedTicketRead],
)
async def unresolved_cases(
    customer_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> list[UnresolvedTicketRead]:
    await CustomerService(session).get_customer_for_tenant(
        customer_id=customer_id,
        tenant_id=auth_context.tenant.id,
    )
    tickets = await SupportContextService(session).unresolved_tickets(customer_id)
    return [UnresolvedTicketRead.model_validate(ticket) for ticket in tickets]


@router.get(
    "/customers/{customer_id}/recent-resolutions",
    response_model=list[RecentResolutionRead],
)
async def recent_resolutions(
    customer_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> list[RecentResolutionRead]:
    await CustomerService(session).get_customer_for_tenant(
        customer_id=customer_id,
        tenant_id=auth_context.tenant.id,
    )
    tickets = await SupportContextService(session).recent_resolutions(customer_id)
    return [RecentResolutionRead.model_validate(ticket) for ticket in tickets]


@router.get(
    "/customers/{customer_id}/generation-events",
    response_model=list[MemoryGenerationEventRead],
)
async def generation_events(
    customer_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
) -> list[MemoryGenerationEventRead]:
    await CustomerService(session).get_customer_for_tenant(
        customer_id=customer_id,
        tenant_id=auth_context.tenant.id,
    )
    statement = (
        select(MemoryGenerationEvent)
        .join(Customer, MemoryGenerationEvent.customer_id == Customer.id)
        .where(MemoryGenerationEvent.customer_id == customer_id)
        .where(Customer.tenant_id == auth_context.tenant.id)
        .order_by(MemoryGenerationEvent.created_at.desc())
        .limit(100)
    )
    result = await session.execute(statement)
    return [
        MemoryGenerationEventRead.model_validate(event)
        for event in result.scalars().all()
    ]
