import uuid
from datetime import datetime, timedelta, timezone

from app.models.agent_run import AgentRun, AgentRunStatus
from app.models.agent_step import AgentStep, AgentStepStatus
from app.services.agent_trace import AgentTraceService


def test_trace_orders_events_and_assigns_missing_sequence() -> None:
    service = AgentTraceService(session=None)  # type: ignore[arg-type]
    now = datetime.now(timezone.utc)
    later = now + timedelta(seconds=2)
    events = [
        {
            "event_id": "later",
            "event_type": "notification_created",
            "source_type": "notification",
            "source_id": "later",
            "timestamp": later,
            "title": "Later",
            "summary": "Later event",
        },
        {
            "event_id": "earlier",
            "event_type": "agent_step",
            "source_type": "agent_step",
            "source_id": "earlier",
            "timestamp": now,
            "sequence": 7,
            "title": "Earlier",
            "summary": "Earlier event",
        },
    ]

    ordered = service._order_events(events)

    assert [event["event_id"] for event in ordered] == ["earlier", "later"]
    assert ordered[0]["sequence"] == 7
    assert ordered[1]["sequence"] == 2


def test_step_event_redacts_sensitive_output_and_reports_safe_error() -> None:
    service = AgentTraceService(session=None)  # type: ignore[arg-type]
    step = AgentStep(
        id=uuid.uuid4(),
        agent_run_id=uuid.uuid4(),
        step_name="classify_intent",
        sequence_number=1,
        status=AgentStepStatus.FAILED,
        input_json={},
        output_json={
            "confidence": 0.91,
            "routing_reason_codes": ["high_risk"],
            "password": "super-secret",
        },
        started_at=datetime.now(timezone.utc),
        completed_at=datetime.now(timezone.utc),
        latency_ms=42,
        error_message="Authorization: Bearer abcdefghijklmnopqrstuvwxyz",
    )

    event = service._step_event(step)

    assert event["event_type"] == "intent_classified"
    assert event["confidence"] == 0.91
    assert event["reason_codes"] == ["high_risk"]
    assert event["error_code"] == "step_failed"
    assert "Bearer" not in event["error_message"]
    assert event["output_json"]["password"] == "[REDACTED]"


def test_trace_warnings_include_missing_approval_for_approval_run() -> None:
    service = AgentTraceService(session=None)  # type: ignore[arg-type]
    run = AgentRun(
        id=uuid.uuid4(),
        ticket_id=uuid.uuid4(),
        conversation_id=uuid.uuid4(),
        triggering_message_id=uuid.uuid4(),
        status=AgentRunStatus.WAITING_FOR_APPROVAL,
        requires_approval=True,
        state_json={},
    )

    warnings = service._warnings(run, [], None)

    assert "missing timing data" in warnings
    assert "missing approval record" in warnings
