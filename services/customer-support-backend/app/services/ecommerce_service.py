from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BusinessRuleError, ResourceNotFoundError
from app.models.customer import Customer
from app.models.order import FulfillmentStatus, Order, OrderStatus, PaymentStatus
from app.models.order_item import OrderItem
from app.models.user import User, UserAuthProvider, UserIdentityKind, UserRole

logger = logging.getLogger("supportops.ecommerce")


class EcommerceService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # -------------------------------------------------------------
    # Store Connection Management
    # -------------------------------------------------------------
    async def list_stores(self, *, tenant_id: uuid.UUID) -> list[dict[str, Any]]:
        query = text(
            """
            SELECT id, tenant_id, platform, name, store_url, status, settings, last_sync_at, created_at
            FROM ecommerce_stores
            WHERE tenant_id = :tenant_id
            ORDER BY created_at DESC
            """
        )
        res = await self.session.execute(query, {"tenant_id": tenant_id})
        rows = res.mappings().all()
        return [dict(r) for r in rows]

    async def create_store(
        self,
        *,
        tenant_id: uuid.UUID,
        platform: str,
        name: str,
        store_url: str,
        api_key: str | None = None,
        api_secret: str | None = None,
        access_token: str | None = None,
        webhook_secret: str | None = None,
        settings: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        store_id = uuid.uuid4()
        query = text(
            """
            INSERT INTO ecommerce_stores (
                id, tenant_id, platform, name, store_url, api_key, api_secret,
                access_token, webhook_secret, status, settings, last_sync_at, created_at, updated_at
            ) VALUES (
                :id, :tenant_id, :platform, :name, :store_url, :api_key, :api_secret,
                :access_token, :webhook_secret, 'active', :settings, now(), now(), now()
            ) RETURNING *
            """
        )
        res = await self.session.execute(
            query,
            {
                "id": store_id,
                "tenant_id": tenant_id,
                "platform": platform,
                "name": name,
                "store_url": store_url,
                "api_key": api_key,
                "api_secret": api_secret,
                "access_token": access_token,
                "webhook_secret": webhook_secret,
                "settings": settings or {},
            },
        )
        return dict(res.mappings().one())

    # -------------------------------------------------------------
    # Webhook Signature Verification
    # -------------------------------------------------------------
    @staticmethod
    def verify_shopify_webhook(data: bytes, hmac_header: str, secret: str) -> bool:
        if not hmac_header or not secret:
            return False
        digest = hmac.new(secret.encode("utf-8"), data, hashlib.sha256).digest()
        computed = base64.b64encode(digest).decode("utf-8")
        return hmac.compare_digest(computed, hmac_header)

    @staticmethod
    def verify_woocommerce_webhook(data: bytes, signature_header: str, secret: str) -> bool:
        if not signature_header or not secret:
            return False
        digest = hmac.new(secret.encode("utf-8"), data, hashlib.sha256).digest()
        computed = base64.b64encode(digest).decode("utf-8")
        return hmac.compare_digest(computed, signature_header)

    # -------------------------------------------------------------
    # Order Ingestion and Synchronization
    # -------------------------------------------------------------
    async def ingest_shopify_order(
        self,
        *,
        tenant_id: uuid.UUID,
        payload: dict[str, Any],
    ) -> Order:
        order_number = str(payload.get("order_number") or payload.get("name") or payload.get("id"))
        customer_data = payload.get("customer") or {}
        email = customer_data.get("email") or f"shopify_{customer_data.get('id', 'guest')}@techyfellow.com"
        phone = customer_data.get("phone")
        full_name = f"{customer_data.get('first_name', '')} {customer_data.get('last_name', '')}".strip() or "Shopify Customer"

        # Resolve Customer
        c_stmt = select(Customer).where(
            Customer.tenant_id == tenant_id,
            Customer.external_customer_id == str(customer_data.get("id", order_number)),
        )
        c_res = await self.session.execute(c_stmt)
        customer = c_res.scalar_one_or_none()

        if customer is None:
            user = User(
                id=uuid.uuid4(),
                email=email,
                full_name=full_name,
                role=UserRole.CUSTOMER,
                identity_kind=UserIdentityKind.CUSTOMER,
                auth_provider=UserAuthProvider.CUSTOMER_PORTAL,
                is_active=True,
            )
            self.session.add(user)
            await self.session.flush()

            customer = Customer(
                id=uuid.uuid4(),
                tenant_id=tenant_id,
                user_id=user.id,
                phone=phone,
                external_customer_id=str(customer_data.get("id", order_number)),
                metadata_json={"source": "shopify"},
            )
            self.session.add(customer)
            await self.session.flush()

        # Map Order status
        financial_status = str(payload.get("financial_status", "pending"))
        payment_status = PaymentStatus.PAID if financial_status == "paid" else PaymentStatus.PENDING
        
        fulfill_status_raw = payload.get("fulfillment_status")
        fulfillment_status = FulfillmentStatus.FULFILLED if fulfill_status_raw == "fulfilled" else FulfillmentStatus.UNFULFILLED

        # Check existing order
        o_stmt = select(Order).where(
            Order.tenant_id == tenant_id,
            Order.order_number == order_number,
        )
        o_res = await self.session.execute(o_stmt)
        order = o_res.scalar_one_or_none()

        tracking_number = None
        fulfillments = payload.get("fulfillments", [])
        if fulfillments and isinstance(fulfillments, list):
            tracking_number = fulfillments[0].get("tracking_number")

        total_price = float(payload.get("total_price", 0.0))
        currency = str(payload.get("currency", "BDT"))

        if order is None:
            order = Order(
                id=uuid.uuid4(),
                tenant_id=tenant_id,
                customer_id=customer.id,
                order_number=order_number,
                status=OrderStatus.PROCESSING if payment_status == PaymentStatus.PAID else OrderStatus.PENDING,
                payment_status=payment_status,
                fulfillment_status=fulfillment_status,
                currency=currency,
                total_amount=total_price,
                tracking_number=tracking_number,
                placed_at=datetime.now(UTC),
                metadata_json={
                    "platform": "shopify",
                    "shopify_order_id": payload.get("id"),
                    "line_items": payload.get("line_items", []),
                },
            )
            self.session.add(order)
            await self.session.flush()
        else:
            order.payment_status = payment_status
            order.fulfillment_status = fulfillment_status
            if tracking_number:
                order.tracking_number = tracking_number
            order.metadata_json = {
                **order.metadata_json,
                "line_items": payload.get("line_items", []),
            }
            await self.session.flush()

        return order

    async def ingest_woocommerce_order(
        self,
        *,
        tenant_id: uuid.UUID,
        payload: dict[str, Any],
    ) -> Order:
        order_number = str(payload.get("number") or payload.get("id"))
        billing = payload.get("billing") or {}
        email = billing.get("email") or f"woo_{payload.get('customer_id', 'guest')}@techyfellow.com"
        phone = billing.get("phone")
        full_name = f"{billing.get('first_name', '')} {billing.get('last_name', '')}".strip() or "WooCommerce Customer"

        c_stmt = select(Customer).where(
            Customer.tenant_id == tenant_id,
            Customer.external_customer_id == str(payload.get("customer_id", order_number)),
        )
        c_res = await self.session.execute(c_stmt)
        customer = c_res.scalar_one_or_none()

        if customer is None:
            user = User(
                id=uuid.uuid4(),
                email=email,
                full_name=full_name,
                role=UserRole.CUSTOMER,
                identity_kind=UserIdentityKind.CUSTOMER,
                auth_provider=UserAuthProvider.CUSTOMER_PORTAL,
                is_active=True,
            )
            self.session.add(user)
            await self.session.flush()

            customer = Customer(
                id=uuid.uuid4(),
                tenant_id=tenant_id,
                user_id=user.id,
                phone=phone,
                external_customer_id=str(payload.get("customer_id", order_number)),
                metadata_json={"source": "woocommerce"},
            )
            self.session.add(customer)
            await self.session.flush()

        status_raw = str(payload.get("status", "pending")).lower()
        payment_status = PaymentStatus.PAID if status_raw in ["processing", "completed"] else PaymentStatus.PENDING
        fulfillment_status = FulfillmentStatus.FULFILLED if status_raw == "completed" else FulfillmentStatus.UNFULFILLED

        o_stmt = select(Order).where(
            Order.tenant_id == tenant_id,
            Order.order_number == order_number,
        )
        o_res = await self.session.execute(o_stmt)
        order = o_res.scalar_one_or_none()

        total_price = float(payload.get("total", 0.0))
        currency = str(payload.get("currency", "BDT"))

        if order is None:
            order = Order(
                id=uuid.uuid4(),
                tenant_id=tenant_id,
                customer_id=customer.id,
                order_number=order_number,
                status=OrderStatus.PROCESSING if payment_status == PaymentStatus.PAID else OrderStatus.PENDING,
                payment_status=payment_status,
                fulfillment_status=fulfillment_status,
                currency=currency,
                total_amount=total_price,
                placed_at=datetime.now(UTC),
                metadata_json={
                    "platform": "woocommerce",
                    "woo_order_id": payload.get("id"),
                    "line_items": payload.get("line_items", []),
                },
            )
            self.session.add(order)
            await self.session.flush()
        else:
            order.payment_status = payment_status
            order.fulfillment_status = fulfillment_status
            order.metadata_json = {
                **order.metadata_json,
                "line_items": payload.get("line_items", []),
            }
            await self.session.flush()

        return order
