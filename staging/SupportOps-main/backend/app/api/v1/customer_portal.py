import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authorization import AuthenticatedUser
from app.core.database import get_db_session
from app.core.exceptions import (
    BusinessRuleError,
    ResourceConflictError,
    ResourceNotFoundError,
)
from app.models.conversation import Conversation
from app.models.message import Message, MessageSenderType, MessageVisibility
from app.models.ticket import Ticket, TicketStatus
from app.models.ticket_attachment import TicketAttachment
from app.models.user import UserRole
from app.schemas.customer_portal import (
    CustomerConversationRead,
    CustomerFollowUpCreate,
    CustomerFollowUpResult,
    CustomerMessageRead,
    CustomerPortalClaimExchangeRequest,
    CustomerPortalClaimExchangeResponse,
    CustomerFeedbackDeclineRead,
    CustomerTicketDetail,
    CustomerTicketListItem,
    CustomerTicketListResponse,
    CustomerFeedbackRead,
    CustomerFeedbackCreate,
    CustomerResolutionConfirmationCreate,
    CustomerResolutionConfirmationRead,
)
from app.schemas.ticket import TicketAttachmentRead
from app.schemas.message import MessageCreate
from app.schemas.realtime import (
    PresenceUpdateRequest,
    RealtimeMutationResponse,
    ReceiptMutationResponse,
    TypingUpdateRequest,
)
from app.services.conversation_memory import ConversationMemoryService
from app.services.customer import CustomerService
from app.services.customer_portal_claim import CustomerPortalClaimService
from app.services.customer_safe_status import CustomerSafeStatusService
from app.services.message import MessageService
from app.services.pagination import normalize_pagination, total_pages
from app.services.realtime import RealtimeEventPublisher, RealtimeEventStream
from app.services.realtime_state import RealtimeStateService
from app.services.ticket import TicketService
from app.services.ticket_lifecycle import TicketLifecycleService


router = APIRouter(
    prefix="/customer",
    tags=["Customer Portal"],
)


def ensure_customer(current_user) -> None:
    if current_user.role != UserRole.CUSTOMER:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This route requires a customer account.",
        )


def to_customer_message(message: Message) -> CustomerMessageRead:
    sender_name = message.sender.full_name if message.sender else None
    if message.sender_type == MessageSenderType.CUSTOMER:
        sender_name = sender_name or "You"
    elif message.sender_type == MessageSenderType.AI_AGENT:
        sender_name = "SupGent AI"
    elif message.sender_type == MessageSenderType.SUPPORT_AGENT:
        sender_name = sender_name or "Support Agent"

    return CustomerMessageRead(
        message_id=message.id,
        sender_type=message.sender_type.value,
        sender_user_id=str(message.sender_id) if message.sender_id else None,
        sender_name=sender_name,
        content=message.content,
        created_at=message.created_at,
        delivered_at=message.delivered_at,
        read_at=message.read_at,
        attachments=message.attachments,
    )


@router.post(
    "/portal/claims/exchange",
    response_model=CustomerPortalClaimExchangeResponse,
)
async def exchange_portal_claim(
    payload: CustomerPortalClaimExchangeRequest,
    session: AsyncSession = Depends(get_db_session),
) -> CustomerPortalClaimExchangeResponse:
    service = CustomerPortalClaimService(session)
    try:
        claim, access_token, expires_in = await service.exchange_claim(
            token=payload.token
        )
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Invalid claim.") from exc
    except BusinessRuleError as exc:
        detail = str(exc)
        if "expired" in detail:
            raise HTTPException(status_code=410, detail="Claim expired.") from exc
        if "already been used" in detail:
            raise HTTPException(status_code=409, detail="Claim already used.") from exc
        raise HTTPException(status_code=400, detail="Invalid claim.") from exc

    return CustomerPortalClaimExchangeResponse(
        access_token=access_token,
        expires_in=expires_in,
        ticket_id=claim.ticket_id,
        redirect_url=f"/support/tickets/{claim.ticket_id}",
    )


@router.get(
    "/tickets",
    response_model=CustomerTicketListResponse,
)
async def list_customer_tickets(
    request: Request,
    current_user: AuthenticatedUser,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    session: AsyncSession = Depends(get_db_session),
) -> CustomerTicketListResponse:
    ensure_customer(current_user)
    claims = getattr(request.state, "auth_claims", {}) or {}
    customer_id = claims.get("customer_id")
    tenant_id = claims.get("tenant_id")
    if not customer_id or not tenant_id:
        raise HTTPException(status_code=404, detail="Customer not found.")
    customer = await CustomerService(session).get_customer_for_tenant(
        customer_id=uuid.UUID(str(customer_id)),
        tenant_id=uuid.UUID(str(tenant_id)),
    )
    if customer.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Customer not found.")
    page, page_size = normalize_pagination(page, page_size)

    total = int(
        (
            await session.scalar(
                select(func.count()).select_from(Ticket).where(
                    Ticket.customer_id == customer.id
                )
            )
        )
        or 0
    )
    tickets = (
        (
            await session.execute(
                select(Ticket)
                .where(Ticket.customer_id == customer.id)
                .order_by(Ticket.updated_at.desc(), Ticket.id.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        .scalars()
        .all()
    )

    items: list[CustomerTicketListItem] = []
    message_service = MessageService(session)
    for ticket in tickets:
        conversations = await message_service.conversation_repository.list_by_ticket(
            ticket.id
        )
        conversation = conversations[0] if conversations else None
        visible_messages = (
            await message_service.list_conversation_messages(
                conversation.id,
                visibility=MessageVisibility.CUSTOMER_VISIBLE,
            )
            if conversation is not None
            else []
        )
        last_message = visible_messages[-1] if visible_messages else None
        safe_code, safe_label = CustomerSafeStatusService.map_status(
            ticket.status,
            ticket.feedback_state,
        )
        items.append(
            CustomerTicketListItem(
                ticket_id=ticket.id,
                ticket_number=ticket.ticket_number,
                subject=ticket.subject,
                customer_facing_summary=ticket.customer_facing_summary,
                safe_status_code=safe_code,
                safe_status_label=safe_label,
                created_at=ticket.created_at,
                updated_at=ticket.updated_at,
                last_message_preview=(
                    last_message.content[:140] if last_message is not None else None
                ),
                last_message_at=(
                    last_message.created_at if last_message is not None else None
                ),
            )
        )

    return CustomerTicketListResponse(
        items=items,
        page=page,
        page_size=page_size,
        total=total,
        total_pages=total_pages(total, page_size),
    )


async def _resolve_customer_ticket(
    *,
    request: Request,
    session: AsyncSession,
    current_user,
    ticket_id: uuid.UUID,
) -> tuple[Ticket, Conversation]:
    ensure_customer(current_user)
    claims = getattr(request.state, "auth_claims", {}) or {}
    if str(claims.get("ticket_id") or "") != str(ticket_id):
        raise HTTPException(status_code=404, detail="Ticket not found.")
    customer_id = claims.get("customer_id")
    tenant_id = claims.get("tenant_id")
    conversation_id = claims.get("conversation_id")
    if not customer_id or not tenant_id or not conversation_id:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    customer = await CustomerService(session).get_customer_for_tenant(
        customer_id=uuid.UUID(str(customer_id)),
        tenant_id=uuid.UUID(str(tenant_id)),
    )
    if customer.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    ticket = await TicketService(session).get_ticket_for_tenant(
        ticket_id=ticket_id,
        tenant_id=uuid.UUID(str(tenant_id)),
    )
    if ticket.customer_id != customer.id:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    conversation = await MessageService(session).conversation_repository.get_by_id_for_tenant(
        conversation_id=uuid.UUID(str(conversation_id)),
        tenant_id=uuid.UUID(str(tenant_id)),
    )
    if conversation is None or conversation.ticket_id != ticket.id:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return ticket, conversation


def _reply_state(ticket: Ticket) -> tuple[bool, str | None]:
    if ticket.status == TicketStatus.CLOSED:
        return False, "This ticket is closed and can no longer receive replies."
    return True, None


@router.get(
    "/tickets/{ticket_id}",
    response_model=CustomerTicketDetail,
)
async def get_customer_ticket(
    ticket_id: uuid.UUID,
    request: Request,
    current_user: AuthenticatedUser,
    session: AsyncSession = Depends(get_db_session),
) -> CustomerTicketDetail:
    ticket, conversation = await _resolve_customer_ticket(
        request=request,
        session=session,
        current_user=current_user,
        ticket_id=ticket_id,
    )
    safe_code, safe_label = CustomerSafeStatusService.map_status(
        ticket.status,
        ticket.feedback_state,
    )
    can_reply, reply_block_reason = _reply_state(ticket)
    agent_name = None
    if ticket.assigned_to_id:
        from app.models.user import User
        agent_user = await session.get(User, ticket.assigned_to_id)
        if agent_user:
            agent_name = agent_user.full_name

    from app.models.customer_feedback import CustomerFeedback
    has_feedback = False
    if ticket.status in (TicketStatus.RESOLVED, TicketStatus.CLOSED):
        stmt = select(CustomerFeedback).where(CustomerFeedback.ticket_id == ticket.id)
        result = await session.execute(stmt)
        if result.scalars().first() is not None:
            has_feedback = True

    return CustomerTicketDetail(
        ticket_id=ticket.id,
        ticket_number=ticket.ticket_number,
        subject=ticket.subject,
        customer_facing_summary=ticket.customer_facing_summary,
        safe_category_label=CustomerSafeStatusService.category_label(ticket.category),
        safe_status_code=safe_code,
        safe_status_label=safe_label,
        created_at=ticket.created_at,
        updated_at=ticket.updated_at,
        conversation_id=conversation.id,
        can_reply=can_reply,
        reply_block_reason=reply_block_reason,
        handoff_started_at=ticket.handoff_started_at,
        assigned_to_id=ticket.assigned_to_id,
        assigned_agent_name=agent_name,
        conversation_owner=conversation.owner,
        conversation_runtime_state=conversation.runtime_state.value,
        handoff=conversation.handoff,
        ai_assistance_available=conversation.ai_assistance_available,
        feedback_state=ticket.feedback_state,
        resolution_confirmation_required=(
            ticket.status == TicketStatus.RESOLVED
            and ticket.feedback_state == "eligible"
        ),
        feedback_requested=(
            ticket.status == TicketStatus.RESOLVED
            and ticket.feedback_state == "requested"
        ),
        has_feedback=has_feedback,
    )


@router.get(
    "/tickets/{ticket_id}/messages",
    response_model=CustomerConversationRead,
)
async def get_customer_ticket_messages(
    ticket_id: uuid.UUID,
    request: Request,
    current_user: AuthenticatedUser,
    session: AsyncSession = Depends(get_db_session),
) -> CustomerConversationRead:
    _, conversation = await _resolve_customer_ticket(
        request=request,
        session=session,
        current_user=current_user,
        ticket_id=ticket_id,
    )
    messages = await MessageService(session).list_conversation_messages(
        conversation.id,
        visibility=MessageVisibility.CUSTOMER_VISIBLE,
    )
    return CustomerConversationRead(
        conversation_id=conversation.id,
        messages=[to_customer_message(message) for message in messages],
    )


@router.get(
    "/tickets/{ticket_id}/attachments",
    response_model=list[TicketAttachmentRead],
)
async def list_customer_ticket_attachments(
    ticket_id: uuid.UUID,
    request: Request,
    current_user: AuthenticatedUser,
    session: AsyncSession = Depends(get_db_session),
) -> list[TicketAttachmentRead]:
    ticket, _ = await _resolve_customer_ticket(
        request=request,
        session=session,
        current_user=current_user,
        ticket_id=ticket_id,
    )
    result = await session.execute(
        select(TicketAttachment)
        .where(
            TicketAttachment.ticket_id == ticket.id,
            TicketAttachment.visibility == MessageVisibility.CUSTOMER_VISIBLE.value,
        )
        .order_by(TicketAttachment.created_at.asc())
    )
    return [
        TicketAttachmentRead.model_validate(attachment)
        for attachment in result.scalars().all()
    ]


@router.get(
    "/tickets/{ticket_id}/events",
)
async def stream_customer_ticket_events(
    ticket_id: uuid.UUID,
    request: Request,
    current_user: AuthenticatedUser,
    session: AsyncSession = Depends(get_db_session),
) -> StreamingResponse:
    await _resolve_customer_ticket(
        request=request,
        session=session,
        current_user=current_user,
        ticket_id=ticket_id,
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
async def update_customer_presence(
    ticket_id: uuid.UUID,
    request: Request,
    payload: PresenceUpdateRequest,
    current_user: AuthenticatedUser,
    session: AsyncSession = Depends(get_db_session),
) -> RealtimeMutationResponse:
    await _resolve_customer_ticket(
        request=request,
        session=session,
        current_user=current_user,
        ticket_id=ticket_id,
    )
    service = RealtimeStateService(session)
    if payload.presence == "online":
        await service.heartbeat_presence(
            ticket_id=ticket_id,
            actor_role="customer",
        )
    else:
        await service.set_offline(
            ticket_id=ticket_id,
            actor_role="customer",
        )
    return RealtimeMutationResponse()


@router.post(
    "/tickets/{ticket_id}/typing",
    response_model=RealtimeMutationResponse,
)
async def update_customer_typing(
    ticket_id: uuid.UUID,
    request: Request,
    payload: TypingUpdateRequest,
    current_user: AuthenticatedUser,
    session: AsyncSession = Depends(get_db_session),
) -> RealtimeMutationResponse:
    await _resolve_customer_ticket(
        request=request,
        session=session,
        current_user=current_user,
        ticket_id=ticket_id,
    )
    await RealtimeStateService(session).set_typing(
        ticket_id=ticket_id,
        actor_role="customer",
        is_typing=payload.is_typing,
    )
    return RealtimeMutationResponse()


@router.post(
    "/tickets/{ticket_id}/messages/{message_id}/delivered",
    response_model=ReceiptMutationResponse,
)
async def acknowledge_customer_delivery(
    ticket_id: uuid.UUID,
    message_id: uuid.UUID,
    request: Request,
    current_user: AuthenticatedUser,
    session: AsyncSession = Depends(get_db_session),
) -> ReceiptMutationResponse:
    _, conversation = await _resolve_customer_ticket(
        request=request,
        session=session,
        current_user=current_user,
        ticket_id=ticket_id,
    )
    try:
        message = await RealtimeStateService(session).acknowledge_receipt(
            ticket_id=ticket_id,
            conversation_id=conversation.id,
            message_id=message_id,
            actor_role="customer",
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
async def acknowledge_customer_read(
    ticket_id: uuid.UUID,
    message_id: uuid.UUID,
    request: Request,
    current_user: AuthenticatedUser,
    session: AsyncSession = Depends(get_db_session),
) -> ReceiptMutationResponse:
    _, conversation = await _resolve_customer_ticket(
        request=request,
        session=session,
        current_user=current_user,
        ticket_id=ticket_id,
    )
    try:
        message = await RealtimeStateService(session).acknowledge_receipt(
            ticket_id=ticket_id,
            conversation_id=conversation.id,
            message_id=message_id,
            actor_role="customer",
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


@router.post(
    "/tickets/{ticket_id}/messages",
    response_model=CustomerFollowUpResult,
    status_code=status.HTTP_201_CREATED,
)
async def post_customer_follow_up(
    ticket_id: uuid.UUID,
    payload: CustomerFollowUpCreate,
    request: Request,
    current_user: AuthenticatedUser,
    session: AsyncSession = Depends(get_db_session),
) -> CustomerFollowUpResult:
    ticket, conversation = await _resolve_customer_ticket(
        request=request,
        session=session,
        current_user=current_user,
        ticket_id=ticket_id,
    )
    can_reply, reply_block_reason = _reply_state(ticket)
    if not can_reply:
        raise HTTPException(
            status_code=409,
            detail=reply_block_reason,
        )

    scoped_key = (
        f"customer_followup:{current_user.id}:{ticket.id}:{payload.idempotency_key}"
    )
    existing = await MessageService(session).repository.get_by_metadata_value(
        key="customer_followup_idempotency_key",
        value=scoped_key,
    )
    if existing is not None and existing.conversation_id == conversation.id:
        safe_code, safe_label = CustomerSafeStatusService.map_status(
            ticket.status,
            ticket.feedback_state,
        )
        return CustomerFollowUpResult(
            ticket_id=ticket.id,
            conversation_id=conversation.id,
            message=to_customer_message(existing),
            safe_status_code=safe_code,
            safe_status_label=safe_label,
            can_reply=can_reply,
            reply_block_reason=reply_block_reason,
        )

    message = await MessageService(session).create_message(
        MessageCreate(
            conversation_id=conversation.id,
            sender_id=current_user.id,
            sender_type=MessageSenderType.CUSTOMER,
            visibility=MessageVisibility.CUSTOMER_VISIBLE,
            content=payload.content.strip(),
            model_generated=False,
            message_metadata={
                "customer_followup_idempotency_key": scoped_key,
                "operation": "customer_followup",
            },
            attachments=payload.attachments,
        )
    )

    lifecycle = TicketLifecycleService(session)
    if ticket.status == TicketStatus.WAITING_FOR_CUSTOMER:
        await lifecycle.handle_customer_message(
            ticket_id=ticket.id,
            actor_user_id=current_user.id,
        )
        ticket = await TicketService(session).get_ticket(ticket.id)
    elif ticket.status == TicketStatus.RESOLVED:
        await lifecycle.reopen(
            ticket_id=ticket.id,
            actor_user_id=current_user.id,
            reason="Customer follow-up received.",
            source="customer_message",
        )
        ticket = await TicketService(session).get_ticket(ticket.id)

    await ConversationMemoryService(session).mark_summary_stale(
        ticket_id=ticket.id,
        reason="customer_followup",
    )
    await session.commit()
    await RealtimeEventPublisher().publish_message_committed(
        ticket_id=ticket.id,
        message=message,
    )
    safe_code, safe_label = CustomerSafeStatusService.map_status(
        ticket.status,
        ticket.feedback_state,
    )
    can_reply, reply_block_reason = _reply_state(ticket)
    return CustomerFollowUpResult(
        ticket_id=ticket.id,
        conversation_id=conversation.id,
        message=to_customer_message(message),
        safe_status_code=safe_code,
        safe_status_label=safe_label,
        can_reply=can_reply,
        reply_block_reason=reply_block_reason,
    )


@router.post(
    "/tickets/{ticket_id}/resolution-confirmation",
    response_model=CustomerResolutionConfirmationRead,
)
async def confirm_ticket_resolution(
    ticket_id: uuid.UUID,
    payload: CustomerResolutionConfirmationCreate,
    request: Request,
    current_user: AuthenticatedUser,
    session: AsyncSession = Depends(get_db_session),
) -> CustomerResolutionConfirmationRead:
    ticket, _ = await _resolve_customer_ticket(
        request=request,
        session=session,
        current_user=current_user,
        ticket_id=ticket_id,
    )
    try:
        result = await TicketLifecycleService(session).confirm_resolution(
            ticket_id=ticket.id,
            actor_user_id=current_user.id,
            resolved=payload.resolved,
        )
    except (BusinessRuleError, ResourceConflictError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Ticket not found.") from exc
    safe_code, safe_label = CustomerSafeStatusService.map_status(
        result.ticket.status,
        result.ticket.feedback_state,
    )
    can_reply, reply_block_reason = _reply_state(result.ticket)
    return CustomerResolutionConfirmationRead(
        ticket_id=result.ticket.id,
        safe_status_code=safe_code,
        safe_status_label=safe_label,
        feedback_state=result.ticket.feedback_state,
        message=(
            "Thank you for confirming. Please share feedback when you have a moment."
            if payload.resolved
            else "Thanks for letting us know. Your ticket will stay open so we can continue helping you."
        ),
        can_reply=can_reply,
        reply_block_reason=reply_block_reason,
    )


@router.post(
    "/tickets/{ticket_id}/feedback",
    response_model=CustomerFeedbackRead,
    status_code=status.HTTP_201_CREATED,
)
async def submit_feedback(
    ticket_id: uuid.UUID,
    payload: CustomerFeedbackCreate,
    request: Request,
    current_user: AuthenticatedUser,
    session: AsyncSession = Depends(get_db_session),
) -> CustomerFeedbackRead:
    ticket, _ = await _resolve_customer_ticket(
        request=request,
        session=session,
        current_user=current_user,
        ticket_id=ticket_id,
    )
    # Check if feedback already exists
    from app.models.customer_feedback import CustomerFeedback
    statement = select(CustomerFeedback).where(CustomerFeedback.ticket_id == ticket.id)
    result = await session.execute(statement)
    existing = result.scalars().first()
    if existing is not None:
        return CustomerFeedbackRead(
            id=existing.id,
            ticket_id=existing.ticket_id,
            rating=existing.rating,
            comment=existing.comment,
            created_at=existing.created_at,
        )

    if ticket.status != TicketStatus.RESOLVED or ticket.feedback_state != "requested":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Feedback can only be submitted after confirmed resolution.",
        )

    feedback = CustomerFeedback(
        ticket_id=ticket.id,
        customer_id=ticket.customer_id,
        rating=payload.rating,
        comment=payload.comment,
    )
    session.add(feedback)
    ticket.feedback_state = "submitted"
    try:
        await TicketLifecycleService(session).close(
            ticket_id=ticket.id,
            actor_user_id=current_user.id,
            closure_reason="resolved_confirmed",
            reason="Feedback submitted after customer-confirmed resolution.",
            source="customer_message",
            commit=False,
        )
        await session.commit()
    except IntegrityError:
        await session.rollback()
        existing = (
            await session.execute(
                select(CustomerFeedback).where(
                    CustomerFeedback.ticket_id == ticket.id,
                    CustomerFeedback.customer_id == ticket.customer_id,
                )
            )
        ).scalars().first()
        if existing is None:
            raise
        return CustomerFeedbackRead(
            id=existing.id,
            ticket_id=existing.ticket_id,
            rating=existing.rating,
            comment=existing.comment,
            created_at=existing.created_at,
        )
    await session.refresh(feedback)

    return CustomerFeedbackRead(
        id=feedback.id,
        ticket_id=feedback.ticket_id,
        rating=feedback.rating,
        comment=feedback.comment,
        created_at=feedback.created_at,
    )


@router.post(
    "/tickets/{ticket_id}/feedback/decline",
    response_model=CustomerFeedbackDeclineRead,
)
async def decline_feedback(
    ticket_id: uuid.UUID,
    request: Request,
    current_user: AuthenticatedUser,
    session: AsyncSession = Depends(get_db_session),
) -> CustomerFeedbackDeclineRead:
    ticket, _ = await _resolve_customer_ticket(
        request=request,
        session=session,
        current_user=current_user,
        ticket_id=ticket_id,
    )
    try:
        result = await TicketLifecycleService(session).decline_feedback(
            ticket_id=ticket.id,
            actor_user_id=current_user.id,
        )
    except (BusinessRuleError, ResourceConflictError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    safe_code, safe_label = CustomerSafeStatusService.map_status(
        result.ticket.status,
        result.ticket.feedback_state,
    )
    return CustomerFeedbackDeclineRead(
        ticket_id=result.ticket.id,
        safe_status_code=safe_code,
        safe_status_label=safe_label,
        feedback_state=result.ticket.feedback_state,
        message="No problem. We closed the ticket and will not ask again.",
    )
