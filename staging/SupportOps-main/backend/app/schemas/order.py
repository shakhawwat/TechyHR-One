from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.models.order import (
    FulfillmentStatus,
    OrderStatus,
    PaymentStatus,
)
from app.schemas.common import EntitySchema


class OrderItemCreate(BaseModel):
    product_id: str | None = Field(
        default=None,
        max_length=100,
    )
    product_name: str = Field(
        min_length=1,
        max_length=255,
    )
    sku: str = Field(
        min_length=1,
        max_length=100,
    )
    quantity: int = Field(
        ge=1,
        le=10_000,
    )
    unit_price: Decimal = Field(
        ge=Decimal("0.00"),
        max_digits=12,
        decimal_places=2,
    )

    @property
    def total_price(self) -> Decimal:
        return self.unit_price * self.quantity


class OrderItemRead(EntitySchema):
    order_id: UUID
    product_id: str | None
    product_name: str
    sku: str
    quantity: int
    unit_price: Decimal
    total_price: Decimal


class OrderCreate(BaseModel):
    customer_id: UUID
    order_number: str = Field(
        min_length=1,
        max_length=50,
    )
    tracking_number: str | None = Field(
        default=None,
        min_length=3,
        max_length=100,
    )
    currency: str = Field(
        default="USD",
        min_length=3,
        max_length=3,
    )
    shipping_amount: Decimal = Field(
        default=Decimal("0.00"),
        ge=Decimal("0.00"),
        max_digits=12,
        decimal_places=2,
    )
    tax_amount: Decimal = Field(
        default=Decimal("0.00"),
        ge=Decimal("0.00"),
        max_digits=12,
        decimal_places=2,
    )
    items: list[OrderItemCreate] = Field(
        min_length=1,
    )

    @model_validator(mode="after")
    def normalize_currency(self) -> "OrderCreate":
        self.currency = self.currency.upper()
        return self


class OrderUpdate(BaseModel):
    tracking_number: str | None = Field(
        default=None,
        min_length=3,
        max_length=100,
    )
    status: OrderStatus | None = None
    payment_status: PaymentStatus | None = None
    fulfillment_status: FulfillmentStatus | None = None
    shipped_at: datetime | None = None
    delivered_at: datetime | None = None
    cancelled_at: datetime | None = None


class OrderRead(EntitySchema):
    customer_id: UUID
    order_number: str
    tracking_number: str | None
    status: OrderStatus
    payment_status: PaymentStatus
    fulfillment_status: FulfillmentStatus
    currency: str
    subtotal_amount: Decimal
    shipping_amount: Decimal
    tax_amount: Decimal
    total_amount: Decimal
    placed_at: datetime | None
    shipped_at: datetime | None
    delivered_at: datetime | None
    cancelled_at: datetime | None
    items: list[OrderItemRead] = Field(default_factory=list)
