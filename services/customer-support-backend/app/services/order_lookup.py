import re
import uuid
from dataclasses import asdict, dataclass
from typing import Literal

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.order import Order
from app.repositories.order import OrderRepository


OrderReferenceType = Literal[
    "order_number",
    "tracking_number",
]


@dataclass(frozen=True)
class ExtractedOrderReference:
    reference_type: OrderReferenceType
    value: str


@dataclass(frozen=True)
class OrderLookupResult:
    matched: bool
    reference_type: OrderReferenceType | None
    reference_value: str | None
    ownership_verified: bool
    order: dict[str, object] | None
    reason: str | None

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


class OrderLookupService:
    order_number_pattern = re.compile(
        r"\bSO-[A-Z0-9][A-Z0-9-]{2,49}\b",
        flags=re.IGNORECASE,
    )

    tracking_number_pattern = re.compile(
        r"\bTRK-[A-Z0-9][A-Z0-9-]{2,96}\b",
        flags=re.IGNORECASE,
    )

    def __init__(self, session: AsyncSession) -> None:
        self.repository = OrderRepository(session)

    @classmethod
    def extract_reference(
        cls,
        text: str,
    ) -> ExtractedOrderReference | None:
        order_match = cls.order_number_pattern.search(text)

        if order_match is not None:
            return ExtractedOrderReference(
                reference_type="order_number",
                value=order_match.group(0).upper(),
            )

        tracking_match = cls.tracking_number_pattern.search(
            text
        )

        if tracking_match is not None:
            return ExtractedOrderReference(
                reference_type="tracking_number",
                value=tracking_match.group(0).upper(),
            )

        return None

    @staticmethod
    def serialize_order(
        order: Order,
    ) -> dict[str, object]:
        latest_event = None

        if order.shipment_events:
            latest = max(
                order.shipment_events,
                key=lambda event: event.occurred_at,
            )

            latest_event = {
                "carrier": latest.carrier,
                "event_code": latest.event_code,
                "status": latest.event_status,
                "description": (
                    latest.event_description
                ),
                "location": latest.event_location,
                "occurred_at": (
                    latest.occurred_at.isoformat()
                ),
                "source": latest.source,
                "retrieved_at": (
                    latest.retrieved_at.isoformat()
                    if latest.retrieved_at
                    else None
                ),
            }

        return {
            "id": str(order.id),
            "order_number": order.order_number,
            "tracking_number": order.tracking_number,
            "status": order.status.value,
            "payment_status": order.payment_status.value,
            "fulfillment_status": (
                order.fulfillment_status.value
            ),
            "currency": order.currency,
            "subtotal_amount": str(
                order.subtotal_amount
            ),
            "shipping_amount": str(
                order.shipping_amount
            ),
            "tax_amount": str(order.tax_amount),
            "total_amount": str(order.total_amount),
            "placed_at": (
                order.placed_at.isoformat()
                if order.placed_at
                else None
            ),
            "shipped_at": (
                order.shipped_at.isoformat()
                if order.shipped_at
                else None
            ),
            "delivered_at": (
                order.delivered_at.isoformat()
                if order.delivered_at
                else None
            ),
            "cancelled_at": (
                order.cancelled_at.isoformat()
                if order.cancelled_at
                else None
            ),
            "item_count": sum(
                item.quantity for item in order.items
            ),
            "items": [
                {
                    "product_name": item.product_name,
                    "sku": item.sku,
                    "quantity": item.quantity,
                    "unit_price": str(item.unit_price),
                    "total_price": str(item.total_price),
                }
                for item in order.items
            ],
            "has_carrier_scan": latest_event is not None,
            "latest_shipment_event": latest_event,
            "source": "orders_database",
            "verified_customer_ownership": True,
        }

    async def lookup(
        self,
        *,
        customer_id: uuid.UUID,
        message: str,
    ) -> OrderLookupResult:
        reference = self.extract_reference(message)

        if reference is None:
            return OrderLookupResult(
                matched=False,
                reference_type=None,
                reference_value=None,
                ownership_verified=False,
                order=None,
                reason="no_order_reference",
            )

        if reference.reference_type == "order_number":
            order = await self.repository.get_by_number(
                reference.value
            )
        else:
            order = (
                await self.repository
                .get_by_tracking_number(
                    reference.value
                )
            )

        if order is None:
            return OrderLookupResult(
                matched=False,
                reference_type=(
                    reference.reference_type
                ),
                reference_value=reference.value,
                ownership_verified=False,
                order=None,
                reason="order_not_found",
            )

        if order.customer_id != customer_id:
            return OrderLookupResult(
                matched=False,
                reference_type=(
                    reference.reference_type
                ),
                reference_value=reference.value,
                ownership_verified=False,
                order=None,
                reason="ownership_mismatch",
            )

        return OrderLookupResult(
            matched=True,
            reference_type=reference.reference_type,
            reference_value=reference.value,
            ownership_verified=True,
            order=self.serialize_order(order),
            reason=None,
        )
