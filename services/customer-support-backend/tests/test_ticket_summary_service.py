from app.services.ticket_summary import TicketSummaryService


def test_summary_source_version_ignores_ticket_updated_at_only() -> None:
    context = {
        "updated_at": "2026-08-11T10:00:00+00:00",
        "order_id": None,
        "order_verified": False,
        "message_count": 1,
        "last_message_id": "message-1",
        "conversation_summary_version": 1,
        "assignment_id": None,
        "approval_status": None,
        "status": "open",
        "resolved_at": None,
        "reopened_at": None,
    }
    first = TicketSummaryService._source_version(context)
    changed_only_by_summary_write = {
        **context,
        "updated_at": "2026-08-11T10:01:00+00:00",
    }
    meaningful_message_change = {
        **changed_only_by_summary_write,
        "message_count": 2,
        "last_message_id": "message-2",
    }

    assert TicketSummaryService._source_version(changed_only_by_summary_write) == first
    assert TicketSummaryService._source_version(meaningful_message_change) != first
