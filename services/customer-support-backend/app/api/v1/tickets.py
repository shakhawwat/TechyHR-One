import uuid
from datetime import datetime
from typing import Annotated
from typing import Literal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authorization import (
    AuthenticatedUser,
    ensure_ticket_update_access,
)
from app.core.database import get_db_session
from app.core.tenant_context import (
    TenantAuthContext,
    TenantStaffContext,
)
from app.models.ticket import TicketCategory, TicketPriority, TicketStatus
from app.models.ticket_attachment import TicketAttachment
from app.models.customer_feedback import CustomerFeedback
from app.models.ticket_summary_snapshot import TicketSummarySnapshot
from app.models.tenant import TenantMembershipRole
from app.schemas.internal_note import (
    TicketInternalNoteCreate,
    TicketInternalNoteListResponse,
    TicketInternalNoteRead,
    TicketInternalNoteUpdate,
)
from app.schemas.response_draft import (
    TicketResponseDraftCreate,
    TicketResponseDraftRead,
    TicketResponseDraftUpdate,
    TicketResponseSendRequest,
    TicketResponseSendResult,
    TicketResponseValidationRequest,
    TicketResponseValidationResult,
)
from app.schemas.ticket import (
    TicketCreate,
    TicketAttachmentRead,
    TicketListResponse,
    TicketRead,
    TicketSummaryRefreshRead,
    TicketUpdate,
)
from app.schemas.workspace import WorkspaceRead
from app.services.customer import CustomerService
from app.services.internal_note import TicketInternalNoteService
from app.services.ticket_response_draft import TicketResponseDraftService
from app.services.ticket import TicketService
from app.services.ticket_query import TicketQueryService
from app.services.ticket_summary import TicketSummaryService
from app.services.workspace import WorkspaceService


router = APIRouter(
    prefix="/tickets",
    tags=["Tickets"],
)

DatabaseSession = Annotated[
    AsyncSession,
    Depends(get_db_session),
]


async def ticket_to_read(
    session: AsyncSession,
    ticket,
    current_user: AuthenticatedUser,
    role: TenantMembershipRole,
) -> TicketRead:
    data = TicketRead.model_validate(ticket)
    result = await session.execute(
        select(TicketSummarySnapshot)
        .where(
            TicketSummarySnapshot.ticket_id == ticket.id,
            TicketSummarySnapshot.is_current.is_(True),
        )
        .order_by(TicketSummarySnapshot.generated_at.desc())
    )
    snapshots = list(result.scalars().all())
    if snapshots:
        data.summary_generated_at = max(snapshot.generated_at for snapshot in snapshots)
        data.summary_current = True
    else:
        data.summary_current = False
    if role == TenantMembershipRole.CUSTOMER:
        data.internal_ai_summary = None
        data.summary = None
        data.customer_feedback_rating = None
        data.customer_feedback_comment = None
        data.customer_feedback_submitted_at = None
    else:
        feedback = (
            await session.execute(
                select(CustomerFeedback)
                .where(CustomerFeedback.ticket_id == ticket.id)
                .order_by(CustomerFeedback.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if feedback is not None:
            data.customer_feedback_rating = feedback.rating
            data.customer_feedback_comment = feedback.comment
            data.customer_feedback_submitted_at = feedback.created_at
    return data


@router.post(
    "",
    response_model=TicketRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_ticket(
    payload: TicketCreate,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> TicketRead:
    await CustomerService(session).get_customer_for_tenant(
        customer_id=payload.customer_id,
        tenant_id=auth_context.tenant.id,
    )

    ticket = await TicketService(session).create_ticket(
        payload,
        tenant_id=auth_context.tenant.id,
    )
    return await ticket_to_read(session, ticket, auth_context.user, auth_context.role)


@router.get(
    "",
    response_model=TicketListResponse,
)
async def list_tickets(
    session: DatabaseSession,
    auth_context: TenantStaffContext,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    search: str | None = Query(default=None, min_length=1, max_length=100),
    status: TicketStatus | None = None,
    priority: TicketPriority | None = None,
    category: TicketCategory | None = None,
    customer_id: uuid.UUID | None = None,
    assigned_agent_id: uuid.UUID | None = None,
    queue_id: uuid.UUID | None = None,
    is_assigned: bool | None = None,
    requires_approval: bool | None = None,
    created_from: datetime | None = None,
    created_to: datetime | None = None,
    sort_by: Literal[
        "created_at",
        "updated_at",
        "ticket_number",
        "priority",
        "status",
    ] = "created_at",
    sort_order: Literal["asc", "desc"] = "desc",
) -> TicketListResponse:
    return await TicketQueryService(session).list_tickets(
        current_user=auth_context.user,
        current_role=auth_context.role,
        tenant_id=auth_context.tenant.id,
        page=page,
        page_size=page_size,
        search=search,
        status=status,
        priority=priority,
        category=category,
        customer_id=customer_id,
        assigned_agent_id=assigned_agent_id,
        queue_id=queue_id,
        is_assigned=is_assigned,
        requires_approval=requires_approval,
        created_from=created_from,
        created_to=created_to,
        sort_by=sort_by,
        sort_order=sort_order,
    )


@router.get(
    "/by-number/{ticket_number}",
    response_model=TicketRead,
)
async def get_ticket_by_number(
    ticket_number: str,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> TicketRead:
    ticket = await TicketService(session).get_ticket_by_number_for_tenant(
        ticket_number=ticket_number,
        tenant_id=auth_context.tenant.id,
    )

    return await ticket_to_read(session, ticket, auth_context.user, auth_context.role)


@router.get(
    "/customer/{customer_id}",
    response_model=list[TicketRead],
)
async def list_customer_tickets(
    customer_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> list[TicketRead]:
    await CustomerService(session).get_customer_for_tenant(
        customer_id=customer_id,
        tenant_id=auth_context.tenant.id,
    )

    tickets = await TicketService(session).list_customer_tickets(
        customer_id,
        tenant_id=auth_context.tenant.id,
    )

    return [
        await ticket_to_read(session, ticket, auth_context.user, auth_context.role)
        for ticket in tickets
    ]


@router.get(
    "/{ticket_id}",
    response_model=TicketRead,
)
async def get_ticket(
    ticket_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> TicketRead:
    ticket = await TicketService(session).get_ticket_for_tenant(
        ticket_id=ticket_id,
        tenant_id=auth_context.tenant.id,
    )

    return await ticket_to_read(session, ticket, auth_context.user, auth_context.role)


@router.patch(
    "/{ticket_id}",
    response_model=TicketRead,
)
async def update_ticket(
    ticket_id: uuid.UUID,
    payload: TicketUpdate,
    session: DatabaseSession,
    auth_context: TenantAuthContext,
) -> TicketRead:
    service = TicketService(session)
    ticket = await service.get_ticket_for_tenant(
        ticket_id=ticket_id,
        tenant_id=auth_context.tenant.id,
    )

    ensure_ticket_update_access(
        auth_context.user,
        ticket,
        role=auth_context.role,
        assigning_ticket=(
            "assigned_to_id" in payload.model_fields_set
        ),
    )

    updated_ticket = await service.update_ticket(
        ticket_id,
        payload,
        tenant_id=auth_context.tenant.id,
    )

    return await ticket_to_read(
        session, updated_ticket, auth_context.user, auth_context.role
    )


@router.post(
    "/{ticket_id}/summaries/refresh",
    response_model=TicketSummaryRefreshRead,
)
async def refresh_ticket_summaries(
    ticket_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> TicketSummaryRefreshRead:
    await TicketService(session).get_ticket_for_tenant(
        ticket_id=ticket_id,
        tenant_id=auth_context.tenant.id,
    )
    summaries = await TicketSummaryService(session).refresh_ticket_summaries(
        ticket_id,
        force=True,
        reason="manual_api_refresh",
    )
    customer = summaries.get("customer")
    internal = summaries.get("internal")
    return TicketSummaryRefreshRead(
        ticket_id=ticket_id,
        customer_facing_summary=customer.summary_text if customer else None,
        internal_ai_summary=internal.summary_text if internal else None,
        summary_generated_at=(
            max(summary.generated_at for summary in summaries.values())
            if summaries
            else None
        ),
        summary_current=bool(summaries),
    )


@router.get(
    "/{ticket_id}/attachments",
    response_model=list[TicketAttachmentRead],
)
async def list_ticket_attachments(
    ticket_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> list[TicketAttachmentRead]:
    await TicketService(session).get_ticket_for_tenant(
        ticket_id=ticket_id,
        tenant_id=auth_context.tenant.id,
    )
    result = await session.execute(
        select(TicketAttachment)
        .where(TicketAttachment.ticket_id == ticket_id)
        .order_by(TicketAttachment.created_at.asc())
    )
    return [
        TicketAttachmentRead.model_validate(attachment)
        for attachment in result.scalars().all()
    ]


# ---------------------------------------------------------------------------
# Internal notes (staff-only)
# ---------------------------------------------------------------------------


@router.get(
    "/{ticket_id}/internal-notes",
    response_model=TicketInternalNoteListResponse,
    summary="List internal notes for a ticket (staff only)",
)
async def list_internal_notes(
    ticket_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> TicketInternalNoteListResponse:
    await TicketService(session).get_ticket_for_tenant(
        ticket_id=ticket_id,
        tenant_id=auth_context.tenant.id,
    )
    svc = TicketInternalNoteService(session)
    notes = await svc.list_notes(
        ticket_id,
        actor=auth_context.user,
        actor_role=auth_context.role,
    )
    reads = [
        TicketInternalNoteRead.model_validate(svc.note_to_read(n)) for n in notes
    ]
    return TicketInternalNoteListResponse(notes=reads, total=len(reads))


@router.post(
    "/{ticket_id}/internal-notes",
    response_model=TicketInternalNoteRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create an internal note on a ticket (staff only)",
)
async def create_internal_note(
    ticket_id: uuid.UUID,
    payload: TicketInternalNoteCreate,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> TicketInternalNoteRead:
    await TicketService(session).get_ticket_for_tenant(
        ticket_id=ticket_id,
        tenant_id=auth_context.tenant.id,
    )
    svc = TicketInternalNoteService(session)
    note_dict = await svc.create_note(
        ticket_id,
        payload.body,
        actor=auth_context.user,
        actor_role=auth_context.role,
    )
    return TicketInternalNoteRead.model_validate(note_dict)


@router.patch(
    "/{ticket_id}/internal-notes/{note_id}",
    response_model=TicketInternalNoteRead,
    summary="Edit an internal note (own notes for agents; any for supervisors)",
)
async def update_internal_note(
    ticket_id: uuid.UUID,
    note_id: uuid.UUID,
    payload: TicketInternalNoteUpdate,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> TicketInternalNoteRead:
    await TicketService(session).get_ticket_for_tenant(
        ticket_id=ticket_id,
        tenant_id=auth_context.tenant.id,
    )
    svc = TicketInternalNoteService(session)
    note_dict = await svc.update_note(
        note_id,
        ticket_id,
        payload.body,
        actor=auth_context.user,
        actor_role=auth_context.role,
    )
    return TicketInternalNoteRead.model_validate(note_dict)


# ---------------------------------------------------------------------------
# Unified workspace (read-only composed view)
# ---------------------------------------------------------------------------


@router.get(
    "/{ticket_id}/workspace",
    response_model=WorkspaceRead,
    summary="Unified agent workspace for a ticket (staff only, read-only)",
)
async def get_ticket_workspace(
    ticket_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> WorkspaceRead:
    await TicketService(session).get_ticket_for_tenant(
        ticket_id=ticket_id,
        tenant_id=auth_context.tenant.id,
    )
    return await WorkspaceService(session).build_workspace(
        ticket_id,
        auth_context.user,
        auth_context.role,
    )


# ---------------------------------------------------------------------------
# Response drafts (staff only)
# ---------------------------------------------------------------------------


@router.post(
    "/{ticket_id}/response-drafts",
    response_model=TicketResponseDraftRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_response_draft(
    ticket_id: uuid.UUID,
    payload: TicketResponseDraftCreate,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> TicketResponseDraftRead:
    await TicketService(session).get_ticket_for_tenant(
        ticket_id=ticket_id,
        tenant_id=auth_context.tenant.id,
    )
    svc = TicketResponseDraftService(session)
    draft = await svc.create_draft(
        ticket_id=ticket_id,
        author_id=auth_context.user.id,
        actor=auth_context.user,
        actor_role=auth_context.role,
        current_text=payload.current_text,
        source_agent_run_id=payload.source_agent_run_id,
        approval_request_id=payload.approval_request_id,
    )
    return TicketResponseDraftRead.model_validate(draft)


@router.patch(
    "/{ticket_id}/response-drafts/{draft_id}",
    response_model=TicketResponseDraftRead,
)
async def update_response_draft(
    ticket_id: uuid.UUID,
    draft_id: uuid.UUID,
    payload: TicketResponseDraftUpdate,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> TicketResponseDraftRead:
    await TicketService(session).get_ticket_for_tenant(
        ticket_id=ticket_id,
        tenant_id=auth_context.tenant.id,
    )
    svc = TicketResponseDraftService(session)
    draft = await svc.update_draft(
        ticket_id=ticket_id,
        draft_id=draft_id,
        current_text=payload.current_text,
        expected_version=payload.expected_version,
        author_id=auth_context.user.id,
        actor=auth_context.user,
        actor_role=auth_context.role,
    )
    return TicketResponseDraftRead.model_validate(draft)


@router.post(
    "/{ticket_id}/response-drafts/{draft_id}/validate",
    response_model=TicketResponseValidationResult,
)
async def validate_response_draft(
    ticket_id: uuid.UUID,
    draft_id: uuid.UUID,
    payload: TicketResponseValidationRequest,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> TicketResponseValidationResult:
    await TicketService(session).get_ticket_for_tenant(
        ticket_id=ticket_id,
        tenant_id=auth_context.tenant.id,
    )
    svc = TicketResponseDraftService(session)
    result = await svc.validate_draft(
        ticket_id=ticket_id,
        draft_id=draft_id,
        actor=auth_context.user,
        actor_role=auth_context.role,
    )
    return TicketResponseValidationResult.model_validate(result)


@router.post(
    "/{ticket_id}/response-drafts/{draft_id}/discard",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def discard_response_draft(
    ticket_id: uuid.UUID,
    draft_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> None:
    await TicketService(session).get_ticket_for_tenant(
        ticket_id=ticket_id,
        tenant_id=auth_context.tenant.id,
    )
    svc = TicketResponseDraftService(session)
    await svc.discard_draft(
        ticket_id=ticket_id,
        draft_id=draft_id,
        actor=auth_context.user,
        actor_role=auth_context.role,
    )


@router.post(
    "/{ticket_id}/response-drafts/{draft_id}/send",
    response_model=TicketResponseSendResult,
)
async def send_response_draft(
    ticket_id: uuid.UUID,
    draft_id: uuid.UUID,
    payload: TicketResponseSendRequest,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> TicketResponseSendResult:
    await TicketService(session).get_ticket_for_tenant(
        ticket_id=ticket_id,
        tenant_id=auth_context.tenant.id,
    )
    svc = TicketResponseDraftService(session)
    result = await svc.send_draft(
        ticket_id=ticket_id,
        draft_id=draft_id,
        author_id=auth_context.user.id,
        actor=auth_context.user,
        actor_role=auth_context.role,
        expected_version=payload.expected_version,
        next_status=payload.next_status,
        attachments=[attachment.model_dump() for attachment in payload.attachments],
    )
    return TicketResponseSendResult.model_validate(result)
