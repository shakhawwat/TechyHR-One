from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.agent_run import AgentRun, AgentRunStatus
from app.models.notification import Notification
from app.models.ticket import Ticket
from app.services.notification import NotificationService


@dataclass(frozen=True)
class SLAAlertScanResult:
    evaluated_at: datetime
    evaluated_cases: int
    warnings_created: int
    breaches_created: int
    duplicates_suppressed: int
    cases_skipped: int


class SLAAlertService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.notification_service = NotificationService(session)

    async def scan_due_alerts(
        self,
        *,
        evaluated_at: datetime | None = None,
        ticket_id: uuid.UUID | None = None,
        tenant_id: uuid.UUID | None = None,
    ) -> SLAAlertScanResult:
        evaluated = evaluated_at or datetime.now(timezone.utc)
        if evaluated.tzinfo is None:
            evaluated = evaluated.replace(tzinfo=timezone.utc)

        stmt = (
            select(
                AgentRun.ticket_id,
                AgentRun.state_json,
            )
            .join(Ticket, AgentRun.ticket_id == Ticket.id)
            .where(
                AgentRun.status == AgentRunStatus.WAITING_FOR_APPROVAL,
                AgentRun.requires_approval.is_(True),
            )
        )
        if ticket_id is not None:
            stmt = stmt.where(AgentRun.ticket_id == ticket_id)
        if tenant_id is not None:
            stmt = stmt.where(Ticket.tenant_id == tenant_id)
        result = await self.session.execute(stmt.order_by(AgentRun.created_at))
        runs = list(result.all())
        dedup_keys = self._candidate_dedup_keys(runs)
        existing_keys = await self._existing_notification_keys(dedup_keys)
        evaluated_cases = 0
        warnings_created = 0
        breaches_created = 0
        duplicates_suppressed = 0
        cases_skipped = 0

        for ticket_id, state_json in runs:
            metadata = dict(state_json or {})
            if not metadata.get("requires_human_handoff"):
                cases_skipped += 1
                continue
            sla_minutes = metadata.get("sla_minutes")
            due_at = self._parse_due_at(metadata.get("sla_due_at"))
            if due_at is None:
                due_at = self._parse_due_at(metadata.get("due_at"))
            if not sla_minutes or due_at is None:
                cases_skipped += 1
                continue

            evaluated_cases += 1
            priority = str(metadata.get("escalation_priority") or "normal")
            if evaluated >= due_at:
                breach_key = self._notification_key(
                    notification_type="sla_breached",
                    ticket_id=ticket_id,
                    due_at=due_at,
                )
                if breach_key in existing_keys:
                    duplicates_suppressed += 1
                    continue
                _, created = await self.notification_service.create_sla_breach(
                    ticket_id=ticket_id,
                    sla_due_at=due_at,
                    priority="urgent" if priority == "urgent" else "high",
                    metadata_json=metadata,
                    commit=False,
                )
                if created:
                    breaches_created += 1
                    existing_keys.add(breach_key)
                else:
                    duplicates_suppressed += 1
                continue

            warning_at = self._warning_time(
                due_at=due_at,
                sla_minutes=int(sla_minutes),
                priority=priority,
            )
            if evaluated < warning_at:
                cases_skipped += 1
                continue

            warning_key = self._notification_key(
                notification_type="sla_warning",
                ticket_id=ticket_id,
                due_at=due_at,
            )
            if warning_key in existing_keys:
                duplicates_suppressed += 1
                continue

            _, created = await self.notification_service.create_sla_warning(
                ticket_id=ticket_id,
                sla_due_at=due_at,
                priority="urgent" if priority == "urgent" else "high",
                metadata_json=metadata,
                commit=False,
            )
            if created:
                warnings_created += 1
                existing_keys.add(warning_key)
            else:
                duplicates_suppressed += 1

        await self.session.commit()

        return SLAAlertScanResult(
            evaluated_at=evaluated,
            evaluated_cases=evaluated_cases,
            warnings_created=warnings_created,
            breaches_created=breaches_created,
            duplicates_suppressed=duplicates_suppressed,
            cases_skipped=cases_skipped,
        )

    @staticmethod
    def _parse_due_at(value: object) -> datetime | None:
        if value is None:
            return None
        if isinstance(value, datetime):
            parsed = value
        elif isinstance(value, str):
            parsed = datetime.fromisoformat(value)
        else:
            return None
        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=timezone.utc)
        return parsed

    @staticmethod
    def _warning_time(
        *,
        due_at: datetime,
        sla_minutes: int,
        priority: str,
    ) -> datetime:
        fraction = (
            settings.sla_urgent_warning_fraction
            if priority == "urgent"
            else settings.sla_warning_fraction
        )
        start_at = due_at - timedelta(minutes=sla_minutes)
        return start_at + timedelta(minutes=sla_minutes * fraction)

    async def _existing_notification_keys(
        self,
        dedup_keys: set[str],
    ) -> set[str]:
        if not dedup_keys:
            return set()

        result = await self.session.execute(
            select(Notification.deduplication_key).where(
                Notification.deduplication_key.in_(dedup_keys)
            )
        )
        return {
            key
            for key in result.scalars().all()
            if key is not None
        }

    def _candidate_dedup_keys(
        self,
        runs: list[tuple[object, object]],
    ) -> set[str]:
        keys: set[str] = set()
        for ticket_id, state_json in runs:
            metadata = dict(state_json or {})
            due_at = self._parse_due_at(metadata.get("sla_due_at"))
            if due_at is None:
                due_at = self._parse_due_at(metadata.get("due_at"))
            if due_at is None:
                continue

            keys.add(
                self._notification_key(
                    notification_type="sla_warning",
                    ticket_id=ticket_id,
                    due_at=due_at,
                )
            )
            keys.add(
                self._notification_key(
                    notification_type="sla_breached",
                    ticket_id=ticket_id,
                    due_at=due_at,
                )
            )
        return keys

    @staticmethod
    def _notification_key(
        *,
        notification_type: str,
        ticket_id: object,
        due_at: datetime,
    ) -> str:
        suffix = "warning" if notification_type == "sla_warning" else "breach"
        return f"sla-{suffix}:{ticket_id}:{due_at.isoformat()}"
