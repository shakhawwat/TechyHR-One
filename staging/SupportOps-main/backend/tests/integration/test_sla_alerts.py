from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID

from app.core.database import AsyncSessionLocal
from app.models.agent_run import AgentRun, AgentRunStatus
from app.models.notification import Notification
from app.services.sla_alerts import SLAAlertService
from tests.integration.test_approvals import create_pending_approval


async def _prepare_waiting_approval_run(
    agent_run_id: str,
    due_at: datetime,
    priority: str = "normal",
) -> UUID:
    async with AsyncSessionLocal() as session:
        run = await session.get(AgentRun, UUID(agent_run_id))
        assert run is not None
        run.status = AgentRunStatus.WAITING_FOR_APPROVAL
        run.requires_approval = True
        run.state_json = {
            "requires_human_handoff": True,
            "sla_minutes": 60,
            "sla_due_at": due_at.isoformat(),
            "escalation_priority": priority,
        }
        ticket_id = run.ticket_id
        await session.commit()
        return ticket_id


async def _scan_due_alerts(evaluated_at: datetime) -> dict[str, int]:
    async with AsyncSessionLocal() as session:
        result = await SLAAlertService(session).scan_due_alerts(
            evaluated_at=evaluated_at
        )
        return {
            "evaluated_cases": result.evaluated_cases,
            "warnings_created": result.warnings_created,
            "breaches_created": result.breaches_created,
            "duplicates_suppressed": result.duplicates_suppressed,
            "cases_skipped": result.cases_skipped,
        }


async def _scan_ticket_due_alerts(
    evaluated_at: datetime,
    ticket_id: UUID,
) -> dict[str, int]:
    async with AsyncSessionLocal() as session:
        result = await SLAAlertService(session).scan_due_alerts(
            evaluated_at=evaluated_at,
            ticket_id=ticket_id,
        )
        return {
            "evaluated_cases": result.evaluated_cases,
            "warnings_created": result.warnings_created,
            "breaches_created": result.breaches_created,
            "duplicates_suppressed": result.duplicates_suppressed,
            "cases_skipped": result.cases_skipped,
        }


async def _count_ticket_notifications(
    ticket_id: str,
    notification_type: str,
) -> int:
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            Notification.__table__.select().where(
                Notification.ticket_id == UUID(ticket_id),
                Notification.notification_type == notification_type,
            )
        )
        return len(result.all())


def test_sla_scan_creates_warning_once_for_eligible_ticket(client) -> None:
    seeded = create_pending_approval(client)
    now = datetime.now(timezone.utc)
    due_at = now + timedelta(minutes=10)
    ticket_id = client.portal.call(
        _prepare_waiting_approval_run,
        seeded["agent_run"]["id"],
        due_at,
    )

    before = client.portal.call(
        _count_ticket_notifications,
        str(ticket_id),
        "sla_warning",
    )
    first = client.portal.call(_scan_ticket_due_alerts, now, ticket_id)
    after_first = client.portal.call(
        _count_ticket_notifications,
        str(ticket_id),
        "sla_warning",
    )
    second = client.portal.call(_scan_ticket_due_alerts, now, ticket_id)
    after_second = client.portal.call(
        _count_ticket_notifications,
        str(ticket_id),
        "sla_warning",
    )

    assert first["warnings_created"] >= 1
    assert after_first == before + 1
    assert second["warnings_created"] == 0
    assert second["duplicates_suppressed"] >= 1
    assert after_second == after_first


def test_sla_scan_skips_noneligible_ticket(client) -> None:
    seeded = create_pending_approval(client)
    now = datetime.now(timezone.utc)
    due_at = now + timedelta(minutes=45)
    ticket_id = client.portal.call(
        _prepare_waiting_approval_run,
        seeded["agent_run"]["id"],
        due_at,
    )

    before = client.portal.call(
        _count_ticket_notifications,
        str(ticket_id),
        "sla_warning",
    )
    result = client.portal.call(_scan_ticket_due_alerts, now, ticket_id)
    after = client.portal.call(
        _count_ticket_notifications,
        str(ticket_id),
        "sla_warning",
    )

    assert result["warnings_created"] >= 0
    assert after == before
