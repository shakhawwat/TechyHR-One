from datetime import datetime, timedelta, timezone

from app.models.ticket import Ticket
from app.services.analytics import AnalyticsService


def test_rate_average_and_percentile_helpers_are_deterministic() -> None:
    service = AnalyticsService(session=None)  # type: ignore[arg-type]

    assert service._rate(1, 4) == 0.25
    assert service._rate(1, 0) == 0.0
    assert service._average([1, 2, 3]) == 2.0
    assert service._percentile([100, 10, 50], 95) == 50


def test_age_buckets_classify_unresolved_ticket_age() -> None:
    now = datetime.now(timezone.utc)
    tickets = [
        Ticket(created_at=now - timedelta(minutes=30)),
        Ticket(created_at=now - timedelta(hours=2)),
        Ticket(created_at=now - timedelta(hours=12)),
        Ticket(created_at=now - timedelta(days=2)),
        Ticket(created_at=now - timedelta(days=5)),
    ]

    buckets = AnalyticsService._age_buckets(tickets, now)

    assert buckets == {
        "under_1_hour": 1,
        "1_to_4_hours": 1,
        "4_to_24_hours": 1,
        "1_to_3_days": 1,
        "over_3_days": 1,
    }
