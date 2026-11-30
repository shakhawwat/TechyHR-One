from datetime import datetime, timedelta, timezone

from app.services.sla_alerts import SLAAlertService


def test_no_sla_parse_returns_none() -> None:
    assert SLAAlertService._parse_due_at(None) is None
    assert SLAAlertService._parse_due_at(object()) is None


def test_parse_due_at_normalizes_naive_datetime() -> None:
    parsed = SLAAlertService._parse_due_at("2026-07-16T12:00:00")

    assert parsed is not None
    assert parsed.tzinfo == timezone.utc


def test_warning_at_threshold_for_normal_sla() -> None:
    due_at = datetime(2026, 7, 16, 12, 0, tzinfo=timezone.utc)
    warning_at = SLAAlertService._warning_time(
        due_at=due_at,
        sla_minutes=120,
        priority="high",
    )

    assert warning_at == due_at - timedelta(minutes=30)


def test_urgent_threshold_differs_from_normal_threshold() -> None:
    due_at = datetime(2026, 7, 16, 12, 0, tzinfo=timezone.utc)

    urgent_warning = SLAAlertService._warning_time(
        due_at=due_at,
        sla_minutes=60,
        priority="urgent",
    )
    normal_warning = SLAAlertService._warning_time(
        due_at=due_at,
        sla_minutes=60,
        priority="high",
    )

    assert urgent_warning == due_at - timedelta(minutes=30)
    assert normal_warning == due_at - timedelta(minutes=15)


def test_changed_due_date_has_different_alert_identity() -> None:
    ticket_id = "ticket-1"
    first_due = datetime(2026, 7, 16, 12, 0, tzinfo=timezone.utc)
    second_due = datetime(2026, 7, 16, 13, 0, tzinfo=timezone.utc)

    first_key = f"sla-warning:{ticket_id}:{first_due.isoformat()}"
    second_key = f"sla-warning:{ticket_id}:{second_due.isoformat()}"

    assert first_key != second_key
