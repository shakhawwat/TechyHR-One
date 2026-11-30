import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authorization import ensure_support_message_access
from app.core.database import get_db_session
from app.core.exceptions import BusinessRuleError
from app.core.tenant_context import TenantStaffContext
from app.schemas.realtime import (
    PresenceUpdateRequest,
    RealtimeMutationResponse,
    ReceiptMutationResponse,
    TypingUpdateRequest,
)
from app.services.realtime import RealtimeEventStream
from app.services.realtime_state import RealtimeStateService
from app.services.message import MessageService
from app.services.ticket import TicketService


router = APIRouter(
    prefix="/staff",
    tags=["Realtime"],
)


@router.get(
    "/tickets/{ticket_id}/events",
)
async def stream_staff_ticket_events(
    ticket_id: uuid.UUID,
    request: Request,
    auth_context: TenantStaffContext,
    session: AsyncSession = Depends(get_db_session),
) -> StreamingResponse:
    ticket = await TicketService(session).get_ticket_for_tenant(
        ticket_id=ticket_id,
        tenant_id=auth_context.tenant.id,
    )
    ensure_support_message_access(
        auth_context.user, ticket, role=auth_context.role
    )

    return StreamingResponse(
        RealtimeEventStream().stream_ticket_events(
            request=request,
            ticket_id=ticket_id,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post(
    "/tickets/{ticket_id}/presence",
    response_model=RealtimeMutationResponse,
)
async def update_staff_presence(
    ticket_id: uuid.UUID,
    payload: PresenceUpdateRequest,
    auth_context: TenantStaffContext,
    session: AsyncSession = Depends(get_db_session),
) -> RealtimeMutationResponse:
    ticket = await TicketService(session).get_ticket_for_tenant(
        ticket_id=ticket_id,
        tenant_id=auth_context.tenant.id,
    )
    ensure_support_message_access(
        auth_context.user, ticket, role=auth_context.role
    )
    service = RealtimeStateService(session)
    if payload.presence == "online":
        await service.heartbeat_presence(
            ticket_id=ticket_id,
            actor_role="support",
        )
    else:
        await service.set_offline(
            ticket_id=ticket_id,
            actor_role="support",
        )
    return RealtimeMutationResponse()


@router.post(
    "/tickets/{ticket_id}/typing",
    response_model=RealtimeMutationResponse,
)
async def update_staff_typing(
    ticket_id: uuid.UUID,
    payload: TypingUpdateRequest,
    auth_context: TenantStaffContext,
    session: AsyncSession = Depends(get_db_session),
) -> RealtimeMutationResponse:
    ticket = await TicketService(session).get_ticket_for_tenant(
        ticket_id=ticket_id,
        tenant_id=auth_context.tenant.id,
    )
    ensure_support_message_access(
        auth_context.user, ticket, role=auth_context.role
    )
    await RealtimeStateService(session).set_typing(
        ticket_id=ticket_id,
        actor_role="support",
        is_typing=payload.is_typing,
    )
    return RealtimeMutationResponse()


@router.post(
    "/tickets/{ticket_id}/messages/{message_id}/delivered",
    response_model=ReceiptMutationResponse,
)
async def acknowledge_staff_delivery(
    ticket_id: uuid.UUID,
    message_id: uuid.UUID,
    auth_context: TenantStaffContext,
    session: AsyncSession = Depends(get_db_session),
) -> ReceiptMutationResponse:
    ticket = await TicketService(session).get_ticket_for_tenant(
        ticket_id=ticket_id,
        tenant_id=auth_context.tenant.id,
    )
    ensure_support_message_access(
        auth_context.user, ticket, role=auth_context.role
    )
    conversations = await MessageService(
        session
    ).conversation_repository.list_by_ticket(ticket.id)
    try:
        message = await RealtimeStateService(session).acknowledge_receipt(
            ticket_id=ticket_id,
            conversation_id=conversations[0].id,
            message_id=message_id,
            actor_role="support",
            receipt="delivered",
        )
    except BusinessRuleError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    return ReceiptMutationResponse(
        message_id=message.id,
        delivered_at=message.delivered_at,
        read_at=message.read_at,
    )


@router.post(
    "/tickets/{ticket_id}/messages/{message_id}/read",
    response_model=ReceiptMutationResponse,
)
async def acknowledge_staff_read(
    ticket_id: uuid.UUID,
    message_id: uuid.UUID,
    auth_context: TenantStaffContext,
    session: AsyncSession = Depends(get_db_session),
) -> ReceiptMutationResponse:
    ticket = await TicketService(session).get_ticket_for_tenant(
        ticket_id=ticket_id,
        tenant_id=auth_context.tenant.id,
    )
    ensure_support_message_access(
        auth_context.user, ticket, role=auth_context.role
    )
    conversations = await MessageService(
        session
    ).conversation_repository.list_by_ticket(ticket.id)
    try:
        message = await RealtimeStateService(session).acknowledge_receipt(
            ticket_id=ticket_id,
            conversation_id=conversations[0].id,
            message_id=message_id,
            actor_role="support",
            receipt="read",
        )
    except BusinessRuleError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    return ReceiptMutationResponse(
        message_id=message.id,
        delivered_at=message.delivered_at,
        read_at=message.read_at,
    )
