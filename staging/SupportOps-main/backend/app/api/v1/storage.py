import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db_session
from app.core.dependencies import CurrentUser
from app.core.tenant_context import get_current_auth_context
from app.models.message_attachment import MessageAttachment
from app.models.message import Message, MessageVisibility
from app.models.conversation import Conversation
from app.models.customer import Customer
from app.models.tenant import TenantMembershipRole
from app.models.ticket import Ticket
from app.services.storage import (
    StorageObjectNotFoundError,
    StorageService,
    iter_stored_object,
)

router = APIRouter(
    prefix="/storage",
    tags=["Storage"],
)

class UploadResponse(BaseModel):
    storage_key: str
    file_name: str
    content_type: str
    file_size_bytes: int


async def _get_ticket_for_storage(
    *,
    session: AsyncSession,
    ticket_id: uuid.UUID,
) -> Ticket:
    ticket = await session.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    return ticket


async def _ensure_customer_storage_access(
    *,
    request: Request,
    session: AsyncSession,
    current_user,
    ticket: Ticket,
    message: Message | None = None,
) -> Customer:
    claims = getattr(request.state, "auth_claims", {}) or {}
    if str(claims.get("tenant_id") or "") != str(ticket.tenant_id):
        raise HTTPException(status_code=404, detail="Attachment not found.")
    if str(claims.get("ticket_id") or "") != str(ticket.id):
        raise HTTPException(status_code=404, detail="Attachment not found.")
    if message is not None and str(claims.get("conversation_id") or "") != str(message.conversation_id):
        raise HTTPException(status_code=404, detail="Attachment not found.")
    customer_result = await session.execute(
        select(Customer).where(
            Customer.id == ticket.customer_id,
            Customer.user_id == current_user.id,
            Customer.tenant_id == ticket.tenant_id,
        )
    )
    customer = customer_result.scalars().one_or_none()
    if customer is None:
        raise HTTPException(status_code=404, detail="Attachment not found.")
    if str(claims.get("customer_id") or "") != str(customer.id):
        raise HTTPException(status_code=404, detail="Attachment not found.")
    if message is not None and message.visibility != MessageVisibility.CUSTOMER_VISIBLE:
        raise HTTPException(status_code=404, detail="Attachment not found.")
    return customer


def _ensure_staff_ticket_access(*, current_user, role: TenantMembershipRole, ticket: Ticket) -> None:
    if role in {
        TenantMembershipRole.SUPERVISOR,
        TenantMembershipRole.ADMINISTRATOR,
    }:
        return
    if role == TenantMembershipRole.SUPPORT_AGENT and ticket.assigned_to_id == current_user.id:
        return
    raise HTTPException(status_code=404, detail="Attachment not found.")


@router.post(
    "/upload",
    response_model=UploadResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_file(
    request: Request,
    current_user: CurrentUser,
    session: AsyncSession = Depends(get_db_session),
    ticket_id: uuid.UUID = Form(...),
    file: UploadFile = File(...),
) -> UploadResponse:
    ticket = await _get_ticket_for_storage(session=session, ticket_id=ticket_id)
    auth_scope = getattr(request.state, "auth_scope", "staff")
    if auth_scope == "customer_portal":
        await _ensure_customer_storage_access(
            request=request,
            session=session,
            current_user=current_user,
            ticket=ticket,
        )
        tenant_id = ticket.tenant_id
    else:
        auth_context = await get_current_auth_context(
            request=request,
            current_user=current_user,
            session=session,
        )
        if ticket.tenant_id != auth_context.tenant.id:
            raise HTTPException(status_code=404, detail="Ticket not found.")
        _ensure_staff_ticket_access(
            current_user=current_user,
            role=auth_context.role,
            ticket=ticket,
        )
        tenant_id = auth_context.tenant.id

    storage_service = StorageService()
    storage_key = await storage_service.save_upload(
        file,
        tenant_id=tenant_id,
    )
    return UploadResponse(
        storage_key=storage_key,
        file_name=file.filename or "unknown",
        content_type=file.content_type or "application/octet-stream",
        file_size_bytes=file.size or 0,
    )

@router.get(
    "/download/{storage_key:path}",
    status_code=status.HTTP_200_OK,
)
async def download_file(
    storage_key: str,
    request: Request,
    current_user: CurrentUser,
    session: AsyncSession = Depends(get_db_session),
):
    # Lookup attachment by storage_key
    result = await session.execute(
        select(MessageAttachment)
        .options(
            selectinload(MessageAttachment.message).selectinload(Message.conversation).selectinload(Conversation.ticket)
        )
        .where(MessageAttachment.storage_key == storage_key)
    )
    attachment = result.scalars().one_or_none()
    
    if not attachment:
        raise HTTPException(status_code=404, detail="Attachment not found.")
        
    message = attachment.message
    if not message:
        raise HTTPException(status_code=404, detail="Message not found.")
        
    conversation = message.conversation
    ticket = conversation.ticket

    auth_scope = getattr(request.state, "auth_scope", "staff")
    if auth_scope == "customer_portal":
        await _ensure_customer_storage_access(
            request=request,
            session=session,
            current_user=current_user,
            ticket=ticket,
            message=message,
        )
    else:
        auth_context = await get_current_auth_context(
            request=request,
            current_user=current_user,
            session=session,
        )
        if ticket.tenant_id != auth_context.tenant.id:
            raise HTTPException(
                status_code=404,
                detail="Attachment not found.",
            )
        _ensure_staff_ticket_access(
            current_user=current_user,
            role=auth_context.role,
            ticket=ticket,
        )

    storage_service = StorageService()
    try:
        stored_object = await storage_service.open_for_read(storage_key)
    except StorageObjectNotFoundError as exc:
        raise HTTPException(status_code=404, detail="File not found.") from exc

    headers = {
        "Content-Disposition": f'inline; filename="{attachment.file_name}"',
        "Cache-Control": "private, max-age=3600",
        "X-Content-Type-Options": "nosniff",
    }
    if stored_object.content_length is not None:
        headers["Content-Length"] = str(stored_object.content_length)

    return StreamingResponse(
        iter_stored_object(stored_object),
        media_type=attachment.content_type,
        headers=headers,
    )
