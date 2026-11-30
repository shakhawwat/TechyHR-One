from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.ticket import Ticket


class TicketTrendService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def trends(
        self,
        *,
        tenant_id: uuid.UUID,
        start_at: datetime,
        end_at: datetime,
    ) -> dict[str, list[dict[str, object]]]:
        return {
            "creation_trend": await self._trend(
                tenant_id=tenant_id,
                timestamp_column=Ticket.created_at,
                start_at=start_at,
                end_at=end_at,
            ),
            "resolution_trend": await self._trend(
                tenant_id=tenant_id,
                timestamp_column=Ticket.resolved_at,
                start_at=start_at,
                end_at=end_at,
            ),
        }

    async def _trend(
        self,
        *,
        tenant_id: uuid.UUID,
        timestamp_column,
        start_at: datetime,
        end_at: datetime,
    ) -> list[dict[str, object]]:
        day = func.date_trunc("day", timestamp_column).label("day")
        rows = (
            await self.session.execute(
                select(day, func.count(Ticket.id).label("count"))
                .where(
                    Ticket.tenant_id == tenant_id,
                    timestamp_column.is_not(None),
                    timestamp_column >= start_at,
                    timestamp_column <= end_at,
                )
                .group_by(day)
                .order_by(day)
            )
        ).all()
        return [
            {
                "date": bucket.date().isoformat(),
                "count": int(count),
            }
            for bucket, count in rows
        ]
