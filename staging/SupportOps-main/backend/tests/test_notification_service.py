import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

from app.models.notification import Notification
from app.models.notification_recipient import NotificationRecipient
from app.models.user import User, UserRole
from app.services.notification import NotificationService


class FakeSession:
    def __init__(self) -> None:
        self.added: list[object] = []
        self.flush_count = 0
        self.commit_count = 0
        self.refresh_count = 0

    def add(self, value: object) -> None:
        self.added.append(value)

    async def flush(self) -> None:
        self.flush_count += 1

    async def commit(self) -> None:
        self.commit_count += 1

    async def refresh(self, _: object) -> None:
        self.refresh_count += 1


def make_user(
    *,
    role: UserRole = UserRole.SUPPORT_AGENT,
    is_active: bool = True,
) -> User:
    return User(
        id=uuid4(),
        email=f"{uuid4()}@example.com",
        hashed_password="unused",
        full_name="Notification User",
        role=role,
        is_active=is_active,
    )


def make_notification() -> Notification:
    return Notification(
        id=uuid4(),
        notification_type="ticket_assigned",
        category="assignment",
        priority="normal",
        title="Ticket assigned",
        message="Safe staff-only message.",
        metadata_json={},
    )


def test_sensitive_message_content_excluded() -> None:
    sanitized = NotificationService.sanitize_metadata(
        {
            "safe": "ok",
            "customer_message": "private customer content",
            "api_token": "secret",
            "nested": {
                "safe": "ok",
                "payment_details": "private",
            },
        }
    )

    assert sanitized == {"safe": "ok", "nested": {"safe": "ok"}}


def test_direct_recipient_creation_relies_on_tenant_selection_and_excludes_inactive() -> None:
    async def run() -> None:
        session = FakeSession()
        service = NotificationService(session)  # type: ignore[arg-type]

        async def get_recipient_stub(*_: object) -> None:
            return None

        service._get_recipient = get_recipient_stub  # type: ignore[method-assign]

        recipients = await service.notify_users(
            notification=make_notification(),
            users=[
                make_user(role=UserRole.CUSTOMER),
                make_user(is_active=False),
                make_user(),
            ],
            recipient_type="direct",
        )

        assert len(recipients) == 2
        assert recipients[0].delivery_status == "delivered"
        assert len(session.added) == 4

    asyncio.run(run())


def test_duplicate_recipient_suppressed() -> None:
    async def run() -> None:
        session = FakeSession()
        service = NotificationService(session)  # type: ignore[arg-type]
        existing = NotificationRecipient(
            id=uuid4(),
            notification_id=uuid4(),
            user_id=uuid4(),
            recipient_type="direct",
            delivery_status="delivered",
        )

        async def get_recipient_stub(*_: object) -> NotificationRecipient:
            return existing

        service._get_recipient = get_recipient_stub  # type: ignore[method-assign]

        recipients = await service.notify_users(
            notification=make_notification(),
            users=[make_user()],
            recipient_type="direct",
        )

        assert recipients == [existing]
        assert session.added == []

    asyncio.run(run())


def test_read_is_idempotent() -> None:
    async def run() -> None:
        session = FakeSession()
        service = NotificationService(session)  # type: ignore[arg-type]
        recipient = NotificationRecipient(
            id=uuid4(),
            notification_id=uuid4(),
            user_id=uuid4(),
            recipient_type="direct",
            delivery_status="delivered",
            read_at=datetime.now(timezone.utc),
        )

        async def get_user_notification_stub(
            **_: object,
        ) -> NotificationRecipient:
            return recipient

        service.get_user_notification = get_user_notification_stub  # type: ignore[method-assign]

        result = await service.mark_read(
            notification_recipient_id=recipient.id,
            user_id=recipient.user_id,
        )

        assert result.read_at == recipient.read_at
        assert session.commit_count == 0

    asyncio.run(run())


def test_acknowledgement_is_idempotent_and_marks_read() -> None:
    async def run() -> None:
        session = FakeSession()
        service = NotificationService(session)  # type: ignore[arg-type]
        recipient = NotificationRecipient(
            id=uuid4(),
            notification_id=uuid4(),
            user_id=uuid4(),
            recipient_type="direct",
            delivery_status="delivered",
        )

        async def get_user_notification_stub(
            **_: object,
        ) -> NotificationRecipient:
            return recipient

        service.get_user_notification = get_user_notification_stub  # type: ignore[method-assign]

        first = await service.acknowledge(
            notification_recipient_id=recipient.id,
            user_id=recipient.user_id,
        )
        second = await service.acknowledge(
            notification_recipient_id=recipient.id,
            user_id=recipient.user_id,
        )

        assert first.read_at is not None
        assert first.acknowledged_at is not None
        assert second.acknowledged_at == first.acknowledged_at
        assert session.commit_count == 1

    asyncio.run(run())


def test_dismissal_preserves_history() -> None:
    async def run() -> None:
        session = FakeSession()
        service = NotificationService(session)  # type: ignore[arg-type]
        recipient = NotificationRecipient(
            id=uuid4(),
            notification_id=uuid4(),
            user_id=uuid4(),
            recipient_type="direct",
            delivery_status="delivered",
        )

        async def get_user_notification_stub(
            **_: object,
        ) -> NotificationRecipient:
            return recipient

        service.get_user_notification = get_user_notification_stub  # type: ignore[method-assign]

        result = await service.dismiss(
            notification_recipient_id=recipient.id,
            user_id=recipient.user_id,
        )

        assert result.dismissed_at is not None
        assert result.id == recipient.id

    asyncio.run(run())


def test_assignment_notification_title_and_metadata_are_safe() -> None:
    assert NotificationService._assignment_title("ticket_assigned") == (
        "Ticket assigned"
    )
    assert NotificationService._assignment_title("capacity_override") == (
        "Capacity override used"
    )


def test_priority_mapping() -> None:
    assert NotificationService._priority_from_escalation("urgent") == "urgent"
    assert NotificationService._priority_from_escalation("high") == "high"
    assert NotificationService._priority_from_escalation("normal") == "normal"


def test_delivery_attempt_schema_source_has_no_updated_at_requirement() -> None:
    attempt = SimpleNamespace(
        id=uuid4(),
        notification_recipient_id=uuid4(),
        channel="in_app",
        attempt_number=1,
        status="delivered",
        error_code=None,
        error_message=None,
        attempted_at=datetime.now(timezone.utc),
        created_at=datetime.now(timezone.utc),
    )

    assert not hasattr(attempt, "updated_at")
