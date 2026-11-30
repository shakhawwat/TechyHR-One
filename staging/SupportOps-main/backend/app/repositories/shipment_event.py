import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.shipment_event import ShipmentEvent


class ShipmentEventRepository:
    def __init__(
        self,
        session: AsyncSession,
    ) -> None:
        self.session = session

    async def create(
        self,
        *,
        order_id: uuid.UUID,
        tracking_number: str,
        carrier: str,
        event_code: str | None,
        event_status: str,
        event_description: str | None,
        event_location: str | None,
        occurred_at: datetime,
        source: str,
        retrieved_at: datetime | None,
    ) -> ShipmentEvent:
        event = ShipmentEvent(
            order_id=order_id,
            tracking_number=tracking_number,
            carrier=carrier,
            event_code=event_code,
            event_status=event_status,
            event_description=event_description,
            event_location=event_location,
            occurred_at=occurred_at,
            source=source,
            retrieved_at=retrieved_at,
        )

        self.session.add(event)
        await self.session.flush()

        return event

    async def list_by_order(
        self,
        order_id: uuid.UUID,
    ) -> list[ShipmentEvent]:
        statement = (
            select(ShipmentEvent)
            .where(
                ShipmentEvent.order_id == order_id
            )
            .order_by(
                ShipmentEvent.occurred_at.desc()
            )
        )

        result = await self.session.execute(statement)
        return list(result.scalars().all())

    async def get_latest_by_order(
        self,
        order_id: uuid.UUID,
    ) -> ShipmentEvent | None:
        statement = (
            select(ShipmentEvent)
            .where(
                ShipmentEvent.order_id == order_id
            )
            .order_by(
                ShipmentEvent.occurred_at.desc()
            )
            .limit(1)
        )

        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def get_latest_by_tracking_number(
        self,
        tracking_number: str,
    ) -> ShipmentEvent | None:
        statement = (
            select(ShipmentEvent)
            .where(
                ShipmentEvent.tracking_number
                == tracking_number
            )
            .order_by(
                ShipmentEvent.occurred_at.desc()
            )
            .limit(1)
        )

        result = await self.session.execute(statement)
        return result.scalar_one_or_none()
