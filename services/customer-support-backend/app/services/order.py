import uuid
from decimal import Decimal

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    ResourceConflictError,
    ResourceNotFoundError,
)
from app.models.order import Order
from app.repositories.customer import CustomerRepository
from app.repositories.order import OrderRepository
from app.schemas.order import OrderCreate, OrderUpdate


class OrderService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repository = OrderRepository(session)
        self.customer_repository = CustomerRepository(session)

    async def create_order(
        self,
        payload: OrderCreate,
        *,
        tenant_id: uuid.UUID,
    ) -> Order:
        customer = await self.customer_repository.get_by_id_for_tenant(
            customer_id=payload.customer_id,
            tenant_id=tenant_id,
        )

        if customer is None:
            raise ResourceNotFoundError("Customer not found.")

        existing_order = await self.repository.get_by_number_for_tenant(
            order_number=payload.order_number,
            tenant_id=tenant_id,
        )

        if existing_order is not None:
            raise ResourceConflictError(
                "An order with this order number already exists.",
            )

        if payload.tracking_number is not None:
            existing_tracking = await self.repository.get_by_tracking_number_for_tenant(
                tracking_number=payload.tracking_number,
                tenant_id=tenant_id,
            )
            if existing_tracking is not None:
                raise ResourceConflictError(
                    "An order with this tracking number already exists.",
                )

        item_rows: list[dict[str, object]] = []
        subtotal = Decimal("0.00")

        for item in payload.items:
            item_total = (
                item.unit_price * item.quantity
            ).quantize(Decimal("0.01"))

            subtotal += item_total

            item_rows.append(
                {
                    "product_id": item.product_id,
                    "product_name": item.product_name,
                    "sku": item.sku,
                    "quantity": item.quantity,
                    "unit_price": item.unit_price,
                    "total_price": item_total,
                }
            )

        subtotal = subtotal.quantize(Decimal("0.01"))

        total = (
            subtotal
            + payload.shipping_amount
            + payload.tax_amount
        ).quantize(Decimal("0.01"))

        order = await self.repository.create(
            tenant_id=tenant_id,
            customer_id=payload.customer_id,
            order_number=payload.order_number,
            tracking_number=payload.tracking_number,
            currency=payload.currency,
            subtotal_amount=subtotal,
            shipping_amount=payload.shipping_amount,
            tax_amount=payload.tax_amount,
            total_amount=total,
            items=item_rows,
        )

        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ResourceConflictError(
                "Order conflicts with existing data.",
            ) from exc

        refreshed_order = await self.repository.get_by_id_for_tenant(
            order_id=order.id,
            tenant_id=tenant_id,
        )

        if refreshed_order is None:
            raise ResourceNotFoundError("Order not found.")

        return refreshed_order

    async def get_order(
        self,
        order_id: uuid.UUID,
    ) -> Order:
        order = await self.repository.get_by_id(order_id)

        if order is None:
            raise ResourceNotFoundError("Order not found.")

        return order

    async def get_order_for_tenant(
        self,
        *,
        order_id: uuid.UUID,
        tenant_id: uuid.UUID,
    ) -> Order:
        order = await self.repository.get_by_id_for_tenant(
            order_id=order_id,
            tenant_id=tenant_id,
        )

        if order is None:
            raise ResourceNotFoundError("Order not found.")

        return order

    async def get_order_by_number(
        self,
        order_number: str,
    ) -> Order:
        order = await self.repository.get_by_number(order_number)

        if order is None:
            raise ResourceNotFoundError("Order not found.")

        return order

    async def get_order_by_number_for_tenant(
        self,
        *,
        order_number: str,
        tenant_id: uuid.UUID,
    ) -> Order:
        order = await self.repository.get_by_number_for_tenant(
            order_number=order_number,
            tenant_id=tenant_id,
        )

        if order is None:
            raise ResourceNotFoundError("Order not found.")

        return order

    async def list_customer_orders(
        self,
        customer_id: uuid.UUID,
        *,
        tenant_id: uuid.UUID | None = None,
    ) -> list[Order]:
        customer = (
            await self.customer_repository.get_by_id_for_tenant(
                customer_id=customer_id,
                tenant_id=tenant_id,
            )
            if tenant_id is not None
            else await self.customer_repository.get_by_id(customer_id)
        )

        if customer is None:
            raise ResourceNotFoundError("Customer not found.")

        if tenant_id is not None:
            return await self.repository.list_by_customer_for_tenant(
                customer_id=customer_id,
                tenant_id=tenant_id,
            )

        return await self.repository.list_by_customer(customer_id)

    async def update_order(
        self,
        order_id: uuid.UUID,
        payload: OrderUpdate,
        *,
        tenant_id: uuid.UUID,
    ) -> Order:
        order = await self.get_order_for_tenant(
            order_id=order_id,
            tenant_id=tenant_id,
        )

        await self.repository.update(
            order,
            tracking_number=payload.tracking_number,
            status=payload.status,
            payment_status=payload.payment_status,
            fulfillment_status=payload.fulfillment_status,
            shipped_at=payload.shipped_at,
            delivered_at=payload.delivered_at,
            cancelled_at=payload.cancelled_at,
        )

        await self.session.commit()

        refreshed_order = await self.repository.get_by_id_for_tenant(
            order_id=order.id,
            tenant_id=tenant_id,
        )

        if refreshed_order is None:
            raise ResourceNotFoundError("Order not found.")

        return refreshed_order
