import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.order import (
    FulfillmentStatus,
    Order,
    OrderStatus,
    PaymentStatus,
)
from app.models.order_item import OrderItem


class OrderRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_id(
        self,
        order_id: uuid.UUID,
    ) -> Order | None:
        statement = (
            select(Order)
            .options(
                selectinload(Order.items),
                selectinload(Order.shipment_events),
            )
            .where(Order.id == order_id)
        )

        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def get_by_id_for_tenant(
        self,
        *,
        order_id: uuid.UUID,
        tenant_id: uuid.UUID,
    ) -> Order | None:
        statement = (
            select(Order)
            .options(
                selectinload(Order.items),
                selectinload(Order.shipment_events),
            )
            .where(
                Order.id == order_id,
                Order.tenant_id == tenant_id,
            )
        )

        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def get_by_number(
        self,
        order_number: str,
    ) -> Order | None:
        statement = (
            select(Order)
            .options(
                selectinload(Order.items),
                selectinload(Order.shipment_events),
            )
            .where(
                func.upper(Order.order_number)
                == order_number.strip().upper()
            )
        )

        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def get_by_number_for_tenant(
        self,
        *,
        order_number: str,
        tenant_id: uuid.UUID,
    ) -> Order | None:
        statement = (
            select(Order)
            .options(
                selectinload(Order.items),
                selectinload(Order.shipment_events),
            )
            .where(
                func.upper(Order.order_number)
                == order_number.strip().upper(),
                Order.tenant_id == tenant_id,
            )
        )

        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def get_by_tracking_number(
        self,
        tracking_number: str,
    ) -> Order | None:
        statement = (
            select(Order)
            .options(
                selectinload(Order.items),
                selectinload(Order.shipment_events),
            )
            .where(
                Order.tracking_number == tracking_number
            )
        )

        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def get_by_tracking_number_for_tenant(
        self,
        *,
        tracking_number: str,
        tenant_id: uuid.UUID,
    ) -> Order | None:
        statement = (
            select(Order)
            .options(
                selectinload(Order.items),
                selectinload(Order.shipment_events),
            )
            .where(
                Order.tracking_number == tracking_number,
                Order.tenant_id == tenant_id,
            )
        )

        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def list_by_customer(
        self,
        customer_id: uuid.UUID,
    ) -> list[Order]:
        statement = (
            select(Order)
            .options(
                selectinload(Order.items),
                selectinload(Order.shipment_events),
            )
            .where(Order.customer_id == customer_id)
            .order_by(Order.created_at.desc())
        )

        result = await self.session.execute(statement)
        return list(result.scalars().unique().all())

    async def list_by_customer_for_tenant(
        self,
        *,
        customer_id: uuid.UUID,
        tenant_id: uuid.UUID,
    ) -> list[Order]:
        statement = (
            select(Order)
            .options(
                selectinload(Order.items),
                selectinload(Order.shipment_events),
            )
            .where(
                Order.customer_id == customer_id,
                Order.tenant_id == tenant_id,
            )
            .order_by(Order.created_at.desc())
        )

        result = await self.session.execute(statement)
        return list(result.scalars().unique().all())

    async def find_candidates_for_customer(
        self,
        *,
        customer_id: uuid.UUID,
        tenant_id: uuid.UUID,
        product_query: str | None,
        approximate_purchase_date: str | None = None,
        limit: int = 5,
    ) -> list[Order]:
        statement = (
            select(Order)
            .options(
                selectinload(Order.items),
                selectinload(Order.shipment_events),
            )
            .where(
                Order.customer_id == customer_id,
                Order.tenant_id == tenant_id,
            )
        )

        if product_query is not None and product_query.strip():
            clean = f"%{product_query.strip()}%"
            statement = statement.join(OrderItem).where(
                or_(
                    OrderItem.product_name.ilike(clean),
                    OrderItem.sku.ilike(clean),
                )
            )

        if approximate_purchase_date is not None and approximate_purchase_date.strip():
            clean_date = f"%{approximate_purchase_date.strip()}%"
            statement = statement.where(
                func.to_char(Order.placed_at, "YYYY-MM-DD").ilike(clean_date)
            )

        statement = statement.order_by(Order.created_at.desc()).limit(limit)

        result = await self.session.execute(statement)
        return list(result.scalars().unique().all())

    async def create(
        self,
        *,
        tenant_id: uuid.UUID,
        customer_id: uuid.UUID,
        order_number: str,
        tracking_number: str | None,
        currency: str,
        subtotal_amount: Decimal,
        shipping_amount: Decimal,
        tax_amount: Decimal,
        total_amount: Decimal,
        items: list[dict[str, object]],
    ) -> Order:
        order = Order(
            tenant_id=tenant_id,
            customer_id=customer_id,
            order_number=order_number,
            tracking_number=tracking_number,
            currency=currency,
            subtotal_amount=subtotal_amount,
            shipping_amount=shipping_amount,
            tax_amount=tax_amount,
            total_amount=total_amount,
            status=OrderStatus.PENDING,
            payment_status=PaymentStatus.PENDING,
            fulfillment_status=FulfillmentStatus.UNFULFILLED,
            placed_at=datetime.now().astimezone(),
        )

        for item_data in items:
            order.items.append(
                OrderItem(
                    product_id=item_data["product_id"],
                    product_name=item_data["product_name"],
                    sku=item_data["sku"],
                    quantity=item_data["quantity"],
                    unit_price=item_data["unit_price"],
                    total_price=item_data["total_price"],
                )
            )

        self.session.add(order)
        await self.session.flush()

        return order

    async def update(
        self,
        order: Order,
        *,
        tracking_number: str | None,
        status: OrderStatus | None,
        payment_status: PaymentStatus | None,
        fulfillment_status: FulfillmentStatus | None,
        shipped_at: datetime | None,
        delivered_at: datetime | None,
        cancelled_at: datetime | None,
    ) -> Order:
        if tracking_number is not None:
            order.tracking_number = tracking_number

        if status is not None:
            order.status = status

        if payment_status is not None:
            order.payment_status = payment_status

        if fulfillment_status is not None:
            order.fulfillment_status = fulfillment_status

        if shipped_at is not None:
            order.shipped_at = shipped_at

        if delivered_at is not None:
            order.delivered_at = delivered_at

        if cancelled_at is not None:
            order.cancelled_at = cancelled_at

        await self.session.flush()
        return order
