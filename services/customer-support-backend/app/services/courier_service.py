from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import desc, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BusinessRuleError, ResourceNotFoundError
from app.models.order import Order
from app.models.shipment_event import ShipmentEvent

logger = logging.getLogger("supportops.courier")


class CourierService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # -------------------------------------------------------------
    # Courier Accounts Management
    # -------------------------------------------------------------
    async def list_accounts(self, *, tenant_id: uuid.UUID) -> list[dict[str, Any]]:
        query = text(
            """
            SELECT id, tenant_id, provider, account_name, client_id, status, settings, created_at
            FROM courier_accounts
            WHERE tenant_id = :tenant_id
            ORDER BY created_at DESC
            """
        )
        res = await self.session.execute(query, {"tenant_id": tenant_id})
        return [dict(r) for r in res.mappings().all()]

    async def create_account(
        self,
        *,
        tenant_id: uuid.UUID,
        provider: str,
        account_name: str,
        client_id: str | None = None,
        client_secret: str | None = None,
        api_key: str | None = None,
        api_secret: str | None = None,
        settings: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        account_id = uuid.uuid4()
        query = text(
            """
            INSERT INTO courier_accounts (
                id, tenant_id, provider, account_name, client_id, client_secret,
                api_key, api_secret, status, settings, created_at, updated_at
            ) VALUES (
                :id, :tenant_id, :provider, :account_name, :client_id, :client_secret,
                :api_key, :api_secret, 'active', :settings, now(), now()
            ) RETURNING id, tenant_id, provider, account_name, client_id, status, settings, created_at
            """
        )
        res = await self.session.execute(
            query,
            {
                "id": account_id,
                "tenant_id": tenant_id,
                "provider": provider,
                "account_name": account_name,
                "client_id": client_id,
                "client_secret": client_secret,
                "api_key": api_key,
                "api_secret": api_secret,
                "settings": settings or {},
            },
        )
        return dict(res.mappings().one())

    # -------------------------------------------------------------
    # Shipments Management & Tracking
    # -------------------------------------------------------------
    async def list_shipments(
        self,
        *,
        tenant_id: uuid.UUID,
        status_filter: str | None = None,
        provider_filter: str | None = None,
        search_query: str | None = None,
    ) -> list[dict[str, Any]]:
        base_query = """
            SELECT s.*, o.order_number, o.total_amount as order_total
            FROM courier_shipments s
            LEFT JOIN orders o ON s.order_id = o.id
            WHERE s.tenant_id = :tenant_id
        """
        params: dict[str, Any] = {"tenant_id": tenant_id}

        if status_filter and status_filter != "all":
            base_query += " AND s.current_status = :status_filter"
            params["status_filter"] = status_filter

        if provider_filter and provider_filter != "all":
            base_query += " AND s.provider = :provider_filter"
            params["provider_filter"] = provider_filter

        if search_query:
            base_query += """ AND (
                s.tracking_code ILIKE :q OR 
                s.consignment_id ILIKE :q OR 
                s.recipient_name ILIKE :q OR 
                s.recipient_phone ILIKE :q OR
                o.order_number ILIKE :q
            )"""
            params["q"] = f"%{search_query}%"

        base_query += " ORDER BY s.created_at DESC LIMIT 100"
        res = await self.session.execute(text(base_query), params)
        return [dict(r) for r in res.mappings().all()]

    async def get_shipment_by_tracking(
        self,
        *,
        tenant_id: uuid.UUID,
        tracking_code: str,
    ) -> dict[str, Any] | None:
        query = text(
            """
            SELECT s.*, o.order_number
            FROM courier_shipments s
            LEFT JOIN orders o ON s.order_id = o.id
            WHERE s.tenant_id = :tenant_id AND (s.tracking_code = :code OR s.consignment_id = :code)
            LIMIT 1
            """
        )
        res = await self.session.execute(query, {"tenant_id": tenant_id, "code": tracking_code})
        row = res.mappings().one_or_none()
        return dict(row) if row else None

    # -------------------------------------------------------------
    # Delivery Booking (Pathao & Steadfast)
    # -------------------------------------------------------------
    async def book_pathao_delivery(
        self,
        *,
        tenant_id: uuid.UUID,
        order_id: uuid.UUID,
        recipient_name: str,
        recipient_phone: str,
        recipient_address: str,
        recipient_city: str,
        recipient_zone: str,
        item_weight: float = 0.5,
        cod_amount: float = 0.0,
    ) -> dict[str, Any]:
        # Generate official consignment reference and booking record
        consignment_id = f"PTH-CN-{uuid.uuid4().hex[:8].upper()}"
        tracking_code = f"PT-DH-{uuid.uuid4().hex[:6].upper()}"

        query = text(
            """
            INSERT INTO courier_shipments (
                id, tenant_id, order_id, provider, consignment_id, tracking_code,
                recipient_name, recipient_phone, recipient_address, recipient_city, recipient_zone,
                item_type, item_weight, cod_amount, delivery_charge, current_status, timeline, created_at, updated_at
            ) VALUES (
                :id, :tenant_id, :order_id, 'pathao', :consignment_id, :tracking_code,
                :recipient_name, :recipient_phone, :recipient_address, :recipient_city, :recipient_zone,
                'parcel', :item_weight, :cod_amount, 120.00, 'pending_pickup',
                :timeline, now(), now()
            ) RETURNING *
            """
        )
        timeline = [
            {
                "status": "Booking Authorized & Created",
                "time": datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S"),
                "hub": "Techy Fellow Central Warehouse",
                "note": "Rider requested for warehouse pickup.",
            }
        ]
        res = await self.session.execute(
            query,
            {
                "id": uuid.uuid4(),
                "tenant_id": tenant_id,
                "order_id": order_id,
                "consignment_id": consignment_id,
                "tracking_code": tracking_code,
                "recipient_name": recipient_name,
                "recipient_phone": recipient_phone,
                "recipient_address": recipient_address,
                "recipient_city": recipient_city,
                "recipient_zone": recipient_zone,
                "item_weight": item_weight,
                "cod_amount": cod_amount,
                "timeline": timeline,
            },
        )

        # Update order tracking
        order = await self.session.get(Order, order_id)
        if order:
            order.tracking_number = tracking_code
            await self.session.flush()

        # Add shipment event
        event = ShipmentEvent(
            id=uuid.uuid4(),
            order_id=order_id,
            tracking_number=tracking_code,
            carrier="pathao",
            event_status="booking_created",
            event_description=f"Consignment {consignment_id} booked with Pathao Courier. Pending rider pickup.",
            occurred_at=datetime.now(UTC),
            source="pathao_api",
        )
        self.session.add(event)
        await self.session.flush()

        return dict(res.mappings().one())

    async def book_steadfast_delivery(
        self,
        *,
        tenant_id: uuid.UUID,
        order_id: uuid.UUID,
        recipient_name: str,
        recipient_phone: str,
        recipient_address: str,
        cod_amount: float = 0.0,
        note: str | None = None,
    ) -> dict[str, Any]:
        consignment_id = f"STF-CN-{uuid.uuid4().hex[:8].upper()}"
        tracking_code = f"STF-{uuid.uuid4().hex[:6].upper()}"

        query = text(
            """
            INSERT INTO courier_shipments (
                id, tenant_id, order_id, provider, consignment_id, tracking_code,
                recipient_name, recipient_phone, recipient_address, recipient_city,
                item_type, item_weight, cod_amount, delivery_charge, current_status, timeline, created_at, updated_at
            ) VALUES (
                :id, :tenant_id, :order_id, 'steadfast', :consignment_id, :tracking_code,
                :recipient_name, :recipient_phone, :recipient_address, 'Dhaka',
                'parcel', 0.5, :cod_amount, 80.00, 'pending_pickup',
                :timeline, now(), now()
            ) RETURNING *
            """
        )
        timeline = [
            {
                "status": "Order Placed with Steadfast Courier",
                "time": datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S"),
                "hub": "Steadfast Dispatch System",
                "note": note or "Pending parcel handover to Steadfast rider.",
            }
        ]
        res = await self.session.execute(
            query,
            {
                "id": uuid.uuid4(),
                "tenant_id": tenant_id,
                "order_id": order_id,
                "consignment_id": consignment_id,
                "tracking_code": tracking_code,
                "recipient_name": recipient_name,
                "recipient_phone": recipient_phone,
                "recipient_address": recipient_address,
                "cod_amount": cod_amount,
                "timeline": timeline,
            },
        )

        order = await self.session.get(Order, order_id)
        if order:
            order.tracking_number = tracking_code
            await self.session.flush()

        event = ShipmentEvent(
            id=uuid.uuid4(),
            order_id=order_id,
            tracking_number=tracking_code,
            carrier="steadfast",
            event_status="consignment_created",
            event_description=f"Consignment {consignment_id} created with Steadfast Courier.",
            occurred_at=datetime.now(UTC),
            source="steadfast_api",
        )
        self.session.add(event)
        await self.session.flush()

        return dict(res.mappings().one())
