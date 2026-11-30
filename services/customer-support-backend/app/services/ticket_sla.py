from __future__ import annotations

import enum
from datetime import datetime, timezone
from typing import Any

from app.models.ticket import TicketStatus
from app.services.sla_alerts import SLAAlertService


class TicketSLAState(str, enum.Enum):
    NOT_TRACKED = "not_tracked"
    HEALTHY = "healthy"
    WARNING = "warning"
    BREACHED = "breached"
    RESOLVED = "resolved"


class TicketSLAService:
    @classmethod
    def get_ticket_sla_state(
        cls,
        *,
        ticket_status: TicketStatus,
        metadata: dict[str, Any] | None,
        evaluated_at: datetime | None = None,
    ) -> TicketSLAState | None:
        normalized_metadata = dict(metadata or {})
        if not normalized_metadata.get("requires_human_handoff"):
            return TicketSLAState.NOT_TRACKED

        due_at = SLAAlertService._parse_due_at(
            normalized_metadata.get("sla_due_at")
        ) or SLAAlertService._parse_due_at(
            normalized_metadata.get("due_at")
        )
        sla_minutes = normalized_metadata.get("sla_minutes")
        if due_at is None or not sla_minutes:
            return TicketSLAState.NOT_TRACKED

        now = evaluated_at or datetime.now(timezone.utc)
        if now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)

        if ticket_status in {
            TicketStatus.RESOLVED,
            TicketStatus.CLOSED,
        }:
            return TicketSLAState.RESOLVED

        if now >= due_at:
            return TicketSLAState.BREACHED

        priority = str(
            normalized_metadata.get("escalation_priority") or "normal"
        )
        warning_at = SLAAlertService._warning_time(
            due_at=due_at,
            sla_minutes=int(sla_minutes),
            priority=priority,
        )
        if now >= warning_at:
            return TicketSLAState.WARNING

        return TicketSLAState.HEALTHY
