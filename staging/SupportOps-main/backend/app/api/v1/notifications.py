import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db_session
from app.core.tenant_context import TenantStaffContext, TenantSupervisorContext
from app.schemas.notification import (
    NotificationActionRead,
    NotificationInboxItemRead,
    NotificationListRead,
    NotificationRead,
    NotificationUnreadCountRead,
    SLAAlertScanRead,
    TicketNotificationHistoryRead,
)
from app.services.notification import NotificationService
from app.services.sla_alerts import SLAAlertService


router = APIRouter(
    prefix="/notifications",
    tags=["Notifications"],
)

DatabaseSession = Annotated[
    AsyncSession,
    Depends(get_db_session),
]


@router.get(
    "",
    response_model=NotificationListRead,
)
async def list_notifications(
    session: DatabaseSession,
    auth_context: TenantStaffContext,
    unread_only: bool = False,
    category: str | None = None,
    priority: str | None = None,
    notification_type: str | None = None,
    ticket_id: uuid.UUID | None = None,
    limit: int = Query(default=settings.notification_default_page_size, ge=1),
    offset: int = Query(default=0, ge=0),
) -> NotificationListRead:
    safe_limit = min(limit, settings.notification_max_page_size)
    service = NotificationService(session)
    recipients, total = await service.list_user_notifications(
        user_id=auth_context.user.id,
        tenant_id=auth_context.tenant.id,
        unread_only=unread_only,
        category=category,
        priority=priority,
        notification_type=notification_type,
        ticket_id=ticket_id,
        limit=safe_limit,
        offset=offset,
    )
    return NotificationListRead(
        items=[
            NotificationInboxItemRead.model_validate(recipient)
            for recipient in recipients
        ],
        limit=safe_limit,
        offset=offset,
        total=total,
    )


@router.get(
    "/unread-count",
    response_model=NotificationUnreadCountRead,
)
async def unread_count(
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> NotificationUnreadCountRead:
    count = await NotificationService(session).unread_count(
        user_id=auth_context.user.id,
        tenant_id=auth_context.tenant.id,
    )
    return NotificationUnreadCountRead(unread_count=count)


@router.post(
    "/read-all",
    response_model=dict[str, int],
)
async def mark_all_read(
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> dict[str, int]:
    changed = await NotificationService(session).mark_all_read(
        user_id=auth_context.user.id,
        tenant_id=auth_context.tenant.id,
    )
    return {"updated": changed}


@router.post(
    "/sla/scan",
    response_model=SLAAlertScanRead,
)
async def scan_sla_alerts(
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
) -> SLAAlertScanRead:
    result = await SLAAlertService(session).scan_due_alerts(
        tenant_id=auth_context.tenant.id,
    )
    return SLAAlertScanRead(
        evaluated_at=result.evaluated_at,
        evaluated_cases=result.evaluated_cases,
        warnings_created=result.warnings_created,
        breaches_created=result.breaches_created,
        duplicates_suppressed=result.duplicates_suppressed,
        cases_skipped=result.cases_skipped,
    )


@router.get(
    "/tickets/{ticket_id}",
    response_model=TicketNotificationHistoryRead,
)
async def ticket_notifications(
    ticket_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
) -> TicketNotificationHistoryRead:
    notifications = await NotificationService(
        session
    ).list_ticket_notifications(
        ticket_id,
        tenant_id=auth_context.tenant.id,
    )
    return TicketNotificationHistoryRead(
        ticket_id=ticket_id,
        notifications=[
            NotificationRead.model_validate(notification)
            for notification in notifications
        ],
    )


@router.get(
    "/{notification_recipient_id}",
    response_model=NotificationInboxItemRead,
)
async def get_notification(
    notification_recipient_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> NotificationInboxItemRead:
    recipient = await NotificationService(session).get_user_notification(
        notification_recipient_id=notification_recipient_id,
        user_id=auth_context.user.id,
        tenant_id=auth_context.tenant.id,
    )
    return NotificationInboxItemRead.model_validate(recipient)


@router.post(
    "/{notification_recipient_id}/read",
    response_model=NotificationActionRead,
)
async def mark_read(
    notification_recipient_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> NotificationActionRead:
    recipient = await NotificationService(session).mark_read(
        notification_recipient_id=notification_recipient_id,
        user_id=auth_context.user.id,
        tenant_id=auth_context.tenant.id,
    )
    return NotificationActionRead(
        notification_recipient_id=recipient.id,
        read_at=recipient.read_at,
        acknowledged_at=recipient.acknowledged_at,
        dismissed_at=recipient.dismissed_at,
    )


@router.post(
    "/{notification_recipient_id}/acknowledge",
    response_model=NotificationActionRead,
)
async def acknowledge(
    notification_recipient_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> NotificationActionRead:
    recipient = await NotificationService(session).acknowledge(
        notification_recipient_id=notification_recipient_id,
        user_id=auth_context.user.id,
        tenant_id=auth_context.tenant.id,
    )
    return NotificationActionRead(
        notification_recipient_id=recipient.id,
        read_at=recipient.read_at,
        acknowledged_at=recipient.acknowledged_at,
        dismissed_at=recipient.dismissed_at,
    )


@router.post(
    "/{notification_recipient_id}/dismiss",
    response_model=NotificationActionRead,
)
async def dismiss(
    notification_recipient_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> NotificationActionRead:
    recipient = await NotificationService(session).dismiss(
        notification_recipient_id=notification_recipient_id,
        user_id=auth_context.user.id,
        tenant_id=auth_context.tenant.id,
    )
    return NotificationActionRead(
        notification_recipient_id=recipient.id,
        read_at=recipient.read_at,
        acknowledged_at=recipient.acknowledged_at,
        dismissed_at=recipient.dismissed_at,
    )
