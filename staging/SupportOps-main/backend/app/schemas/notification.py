from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class NotificationRead(ORMModel):
    id: UUID
    notification_type: str
    category: str
    priority: str
    title: str
    message: str
    ticket_id: UUID | None
    assignment_id: UUID | None
    approval_request_id: UUID | None
    queue_id: UUID | None
    source_event_type: str | None
    deduplication_key: str | None
    metadata_json: dict[str, object]
    created_at: datetime
    expires_at: datetime | None


class NotificationDeliveryAttemptRead(ORMModel):
    id: UUID
    notification_recipient_id: UUID
    channel: str
    attempt_number: int
    status: str
    error_code: str | None
    error_message: str | None
    attempted_at: datetime
    created_at: datetime


class NotificationRecipientRead(ORMModel):
    id: UUID
    notification_id: UUID
    user_id: UUID
    recipient_type: str
    delivery_status: str
    read_at: datetime | None
    acknowledged_at: datetime | None
    dismissed_at: datetime | None
    created_at: datetime
    updated_at: datetime
    notification: NotificationRead


class NotificationInboxItemRead(NotificationRecipientRead):
    delivery_attempts: list[NotificationDeliveryAttemptRead] = []


class NotificationListRead(BaseModel):
    items: list[NotificationInboxItemRead]
    limit: int
    offset: int
    total: int


class NotificationUnreadCountRead(BaseModel):
    unread_count: int


class NotificationActionRead(BaseModel):
    notification_recipient_id: UUID
    read_at: datetime | None = None
    acknowledged_at: datetime | None = None
    dismissed_at: datetime | None = None


class SLAAlertScanRead(BaseModel):
    evaluated_at: datetime
    evaluated_cases: int
    warnings_created: int
    breaches_created: int
    duplicates_suppressed: int
    cases_skipped: int


class TicketNotificationHistoryRead(BaseModel):
    ticket_id: UUID
    notifications: list[NotificationRead]


class NotificationListQuery(BaseModel):
    unread_only: bool = False
    category: str | None = None
    priority: str | None = None
    notification_type: str | None = None
    ticket_id: UUID | None = None
    limit: int = Field(default=50, ge=1, le=100)
    offset: int = Field(default=0, ge=0)
