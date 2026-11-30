from __future__ import annotations

import logging
import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db_session
from app.core.tenant_context import TenantAuthContext
from app.models.customer import Customer
from app.models.order import Order
from app.models.shipment_event import ShipmentEvent
from app.services.ecommerce_service import EcommerceService

logger = logging.getLogger("supportops.ecommerce_api")

router = APIRouter(
    prefix="/ecommerce",
    tags=["E-Commerce Integrations"],
)

DatabaseSession = Annotated[AsyncSession, Depends(get_db_session)]
DEFAULT_TENANT_ID = uuid.UUID("33f45006-6d99-4934-a88c-3f8c11d8a27d")


class StoreCreateRequest(BaseModel):
    platform: str = Field(..., description="shopify, woocommerce, or custom")
    name: str
    store_url: str
    api_key: str | None = None
    api_secret: str | None = None
    access_token: str | None = None
    webhook_secret: str | None = None
    settings: dict[str, Any] = Field(default_factory=dict)


@router.get("/stores")
async def list_stores(
    session: DatabaseSession,
    auth_context: TenantAuthContext,
):
    service = EcommerceService(session)
    return await service.list_stores(tenant_id=auth_context.tenant.id)


@router.post("/stores", status_code=status.HTTP_201_CREATED)
async def create_store(
    payload: StoreCreateRequest,
    session: DatabaseSession,
    auth_context: TenantAuthContext,
):
    service = EcommerceService(session)
    return await service.create_store(
        tenant_id=auth_context.tenant.id,
        platform=payload.platform,
        name=payload.name,
        store_url=payload.store_url,
        api_key=payload.api_key,
        api_secret=payload.api_secret,
        access_token=payload.access_token,
        webhook_secret=payload.webhook_secret,
        settings=payload.settings,
    )


# -------------------------------------------------------------
# Shopify Webhook
# -------------------------------------------------------------
@router.post("/shopify/webhook")
async def shopify_webhook_ingest(
    request: Request,
    session: DatabaseSession,
    x_shopify_topic: str | None = Header(None),
    x_shopify_hmac_sha256: str | None = Header(None),
    x_shopify_shop_domain: str | None = Header(None),
):
    payload = await request.json()
    service = EcommerceService(session)
    logger.info("Shopify webhook received. Topic: %s, Shop: %s", x_shopify_topic, x_shopify_shop_domain)

    order = await service.ingest_shopify_order(
        tenant_id=DEFAULT_TENANT_ID,
        payload=payload,
    )
    return {"status": "success", "order_id": str(order.id), "order_number": order.order_number}


# -------------------------------------------------------------
# WooCommerce Webhook
# -------------------------------------------------------------
@router.post("/woocommerce/webhook")
async def woocommerce_webhook_ingest(
    request: Request,
    session: DatabaseSession,
    x_wc_webhook_topic: str | None = Header(None),
    x_wc_webhook_signature: str | None = Header(None),
):
    payload = await request.json()
    service = EcommerceService(session)
    logger.info("WooCommerce webhook received. Topic: %s", x_wc_webhook_topic)

    order = await service.ingest_woocommerce_order(
        tenant_id=DEFAULT_TENANT_ID,
        payload=payload,
    )
    return {"status": "success", "order_id": str(order.id), "order_number": order.order_number}


# -------------------------------------------------------------
# Orders & Verified Support Context
# -------------------------------------------------------------
@router.get("/orders")
async def list_orders(
    session: DatabaseSession,
    auth_context: TenantAuthContext,
    customer_id: uuid.UUID | None = Query(None),
    limit: int = Query(50, ge=1, le=100),
):
    stmt = (
        select(Order, Customer)
        .join(Customer, Order.customer_id == Customer.id)
        .where(Order.tenant_id == auth_context.tenant.id)
    )
    if customer_id:
        stmt = stmt.where(Order.customer_id == customer_id)

    stmt = stmt.order_by(desc(Order.created_at)).limit(limit)
    res = await session.execute(stmt)

    orders = []
    for order, customer in res.all():
        orders.append({
            "id": str(order.id),
            "order_number": order.order_number,
            "status": order.status.value if hasattr(order.status, "value") else str(order.status),
            "payment_status": order.payment_status.value if hasattr(order.payment_status, "value") else str(order.payment_status),
            "fulfillment_status": order.fulfillment_status.value if hasattr(order.fulfillment_status, "value") else str(order.fulfillment_status),
            "currency": order.currency,
            "total_amount": float(order.total_amount),
            "tracking_number": order.tracking_number,
            "placed_at": order.placed_at.isoformat() if order.placed_at else None,
            "customer_name": customer.user.full_name if customer.user else "Customer",
            "customer_email": customer.user.email if customer.user else "",
            "customer_phone": customer.phone,
            "items": order.metadata_json.get("items", []),
            "platform": order.metadata_json.get("platform", "store"),
        })

    return orders


@router.get("/orders/{order_number}/verified-context")
async def get_verified_order_context(
    order_number: str,
    session: DatabaseSession,
    auth_context: TenantAuthContext,
):
    stmt = (
        select(Order, Customer)
        .join(Customer, Order.customer_id == Customer.id)
        .where(
            Order.tenant_id == auth_context.tenant.id,
            Order.order_number == order_number,
        )
    )
    res = await session.execute(stmt)
    row = res.one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="Verified order reference not found")

    order, customer = row

    # Fetch latest shipment events
    ev_stmt = (
        select(ShipmentEvent)
        .where(ShipmentEvent.order_id == order.id)
        .order_by(desc(ShipmentEvent.occurred_at))
    )
    ev_res = await session.execute(ev_stmt)
    events = ev_res.scalars().all()

    return {
        "verified": True,
        "order_number": order.order_number,
        "payment_status": order.payment_status.value if hasattr(order.payment_status, "value") else str(order.payment_status),
        "fulfillment_status": order.fulfillment_status.value if hasattr(order.fulfillment_status, "value") else str(order.fulfillment_status),
        "total_amount": float(order.total_amount),
        "currency": order.currency,
        "tracking_number": order.tracking_number,
        "carrier": events[0].carrier if events else None,
        "latest_delivery_event": events[0].event_description if events else None,
        "customer": {
            "name": customer.user.full_name if customer.user else "Customer",
            "email": customer.user.email if customer.user else "",
            "phone": customer.phone,
        },
        "shipment_timeline": [
            {
                "status": e.event_status,
                "description": e.event_description,
                "occurred_at": e.occurred_at.isoformat(),
                "carrier": e.carrier,
            }
            for e in events
        ],
    }
