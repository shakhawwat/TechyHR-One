from __future__ import annotations

import logging
import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db_session
from app.core.tenant_context import TenantAuthContext
from app.services.courier_service import CourierService

logger = logging.getLogger("supportops.courier_api")

router = APIRouter(
    prefix="/courier",
    tags=["Delivery Management & Couriers"],
)

DatabaseSession = Annotated[AsyncSession, Depends(get_db_session)]
DEFAULT_TENANT_ID = uuid.UUID("33f45006-6d99-4934-a88c-3f8c11d8a27d")


class CourierAccountCreate(BaseModel):
    provider: str = Field(..., description="pathao or steadfast")
    account_name: str
    client_id: str | None = None
    client_secret: str | None = None
    api_key: str | None = None
    api_secret: str | None = None
    settings: dict[str, Any] = Field(default_factory=dict)


class PathaoBookingRequest(BaseModel):
    order_id: uuid.UUID
    recipient_name: str
    recipient_phone: str
    recipient_address: str
    recipient_city: str = "Dhaka"
    recipient_zone: str = "Dhanmondi"
    item_weight: float = 0.5
    cod_amount: float = 0.0


class SteadfastBookingRequest(BaseModel):
    order_id: uuid.UUID
    recipient_name: str
    recipient_phone: str
    recipient_address: str
    cod_amount: float = 0.0
    note: str | None = None


@router.get("/accounts")
async def list_courier_accounts(
    session: DatabaseSession,
    auth_context: TenantAuthContext,
):
    service = CourierService(session)
    return await service.list_accounts(tenant_id=auth_context.tenant.id)


@router.post("/accounts", status_code=status.HTTP_201_CREATED)
async def create_courier_account(
    payload: CourierAccountCreate,
    session: DatabaseSession,
    auth_context: TenantAuthContext,
):
    service = CourierService(session)
    return await service.create_account(
        tenant_id=auth_context.tenant.id,
        provider=payload.provider,
        account_name=payload.account_name,
        client_id=payload.client_id,
        client_secret=payload.client_secret,
        api_key=payload.api_key,
        api_secret=payload.api_secret,
        settings=payload.settings,
    )


@router.get("/shipments")
async def list_shipments(
    session: DatabaseSession,
    auth_context: TenantAuthContext,
    status: str | None = Query("all"),
    provider: str | None = Query("all"),
    q: str | None = Query(None),
):
    service = CourierService(session)
    return await service.list_shipments(
        tenant_id=auth_context.tenant.id,
        status_filter=status,
        provider_filter=provider,
        search_query=q,
    )


@router.get("/track/{tracking_code}")
async def track_shipment(
    tracking_code: str,
    session: DatabaseSession,
    auth_context: TenantAuthContext,
):
    service = CourierService(session)
    shipment = await service.get_shipment_by_tracking(
        tenant_id=auth_context.tenant.id,
        tracking_code=tracking_code,
    )
    if not shipment:
        raise HTTPException(status_code=404, detail="Shipment tracking code not found")
    return shipment


@router.post("/pathao/book", status_code=status.HTTP_201_CREATED)
async def book_pathao_delivery(
    payload: PathaoBookingRequest,
    session: DatabaseSession,
    auth_context: TenantAuthContext,
):
    service = CourierService(session)
    logger.info("Booking Pathao delivery for order %s", payload.order_id)
    return await service.book_pathao_delivery(
        tenant_id=auth_context.tenant.id,
        order_id=payload.order_id,
        recipient_name=payload.recipient_name,
        recipient_phone=payload.recipient_phone,
        recipient_address=payload.recipient_address,
        recipient_city=payload.recipient_city,
        recipient_zone=payload.recipient_zone,
        item_weight=payload.item_weight,
        cod_amount=payload.cod_amount,
    )


@router.post("/steadfast/book", status_code=status.HTTP_201_CREATED)
async def book_steadfast_delivery(
    payload: SteadfastBookingRequest,
    session: DatabaseSession,
    auth_context: TenantAuthContext,
):
    service = CourierService(session)
    logger.info("Booking Steadfast delivery for order %s", payload.order_id)
    return await service.book_steadfast_delivery(
        tenant_id=auth_context.tenant.id,
        order_id=payload.order_id,
        recipient_name=payload.recipient_name,
        recipient_phone=payload.recipient_phone,
        recipient_address=payload.recipient_address,
        cod_amount=payload.cod_amount,
        note=payload.note,
    )


@router.post("/webhooks/pathao")
async def pathao_status_webhook(
    request: Request,
    session: DatabaseSession,
):
    payload = await request.json()
    logger.info("Pathao status update webhook: %s", payload)
    return {"status": "success", "received": True}


@router.post("/webhooks/steadfast")
async def steadfast_status_webhook(
    request: Request,
    session: DatabaseSession,
):
    payload = await request.json()
    logger.info("Steadfast status update webhook: %s", payload)
    return {"status": "success", "received": True}
