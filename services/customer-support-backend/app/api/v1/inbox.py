from app.models.user import User
import uuid
from typing import Annotated, Any, Dict, List, Optional
from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc, func, and_

from app.core.database import get_db_session
from app.core.tenant_context import TenantAuthContext
from app.models.conversation import Conversation
from app.models.message import Message
from app.models.customer import Customer
from app.models.ticket import Ticket
from app.models.order import Order
from app.models.courier import CourierShipment

router = APIRouter(
    prefix="/inbox",
    tags=["Unified Inbox"],
)

DatabaseSession = Annotated[AsyncSession, Depends(get_db_session)]

@router.get("/conversations")
async def list_inbox_conversations(
    auth_context: TenantAuthContext,
    db: DatabaseSession,
    channel: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    search: Optional[str] = Query(None),
    limit: int = 50,
):
    """
    Returns list of conversations joined with Ticket for tenant scoping,
    enriched with latest message and customer profile.
    """
    stmt = (
        select(Conversation, Ticket)
        .join(Ticket, Conversation.ticket_id == Ticket.id)
        .where(Ticket.tenant_id == auth_context.tenant.id)
        .order_by(desc(Conversation.last_message_at))
        .limit(limit)
    )

    if channel:
        stmt = stmt.where(Conversation.channel == channel)
    if status_filter:
        stmt = stmt.where(Conversation.status == status_filter)

    result = await db.execute(stmt)
    rows = result.all()

    inbox_items = []
    for conv, ticket in rows:
        # Get customer and associated user info
        cust_stmt = select(Customer, User).outerjoin(User, Customer.user_id == User.id).where(Customer.id == ticket.customer_id)
        cust_res = await db.execute(cust_stmt)
        cust_row = cust_res.first()
        customer = cust_row[0] if cust_row else None
        cust_user = cust_row[1] if cust_row else None

        # Get latest message
        msg_stmt = (
            select(Message)
            .where(Message.conversation_id == conv.id)
            .order_by(desc(Message.created_at))
            .limit(1)
        )
        msg_res = await db.execute(msg_stmt)
        latest_msg = msg_res.scalar_one_or_none()

        customer_name = "Customer"
        customer_email = None
        customer_phone = None
        if cust_user:
            customer_name = cust_user.full_name or "Customer"
            customer_email = cust_user.email
        if customer:
            customer_phone = customer.phone

        if search:
            search_lower = search.lower()
            name_match = search_lower in customer_name.lower()
            last_msg_match = latest_msg and search_lower in (latest_msg.content or "").lower()
            ticket_match = ticket and search_lower in (ticket.subject or "").lower()
            if not (name_match or last_msg_match or ticket_match):
                continue

        inbox_items.append({
            "id": conv.id,
            "channel": conv.channel,
            "status": conv.status,
            "owner_type": conv.owner_type,
            "owner_user_id": conv.owner_user_id,
            "last_message_at": conv.last_message_at,
            "created_at": conv.created_at,
            "customer_id": ticket.customer_id,
            "customer_name": customer_name,
            "customer_email": customer_email,
            "customer_phone": customer_phone,
            "latest_message": {
                "id": latest_msg.id,
                "sender_type": latest_msg.sender_type,
                "body": latest_msg.content,
                "created_at": latest_msg.created_at,
            } if latest_msg else None,
            "ticket": {
                "id": ticket.id,
                "ticket_number": getattr(ticket, "ticket_number", str(ticket.id)[:8]),
                "subject": ticket.subject,
                "status": ticket.status,
                "priority": ticket.priority,
            } if ticket else None,
        })

    return inbox_items

@router.get("/conversations/{conversation_id}/context")
async def get_conversation_full_context(
    conversation_id: uuid.UUID,
    auth_context: TenantAuthContext,
    db: DatabaseSession,
):
    """
    Returns full 360-degree context for center & right panels of Unified Inbox:
    Conversation, Ticket, Messages, Customer Profile, Recent Orders, and Courier Shipments.
    """
    stmt = (
        select(Conversation, Ticket)
        .join(Ticket, Conversation.ticket_id == Ticket.id)
        .where(
            Conversation.id == conversation_id,
            Ticket.tenant_id == auth_context.tenant.id,
        )
    )
    res = await db.execute(stmt)
    row = res.first()
    if not row:
        raise HTTPException(status_code=404, detail="Conversation not found")

    conv, ticket = row

    # Messages
    msgs_stmt = (
        select(Message)
        .where(Message.conversation_id == conv.id)
        .order_by(Message.created_at.asc())
    )
    msgs_res = await db.execute(msgs_stmt)
    messages = msgs_res.scalars().all()

    # Customer & User
    cust_stmt = select(Customer, User).outerjoin(User, Customer.user_id == User.id).where(Customer.id == ticket.customer_id)
    cust_res = await db.execute(cust_stmt)
    cust_row = cust_res.first()
    customer = cust_row[0] if cust_row else None
    cust_user = cust_row[1] if cust_row else None

    # Orders for this customer
    orders_stmt = (
        select(Order)
        .where(
            Order.tenant_id == auth_context.tenant.id,
            Order.customer_id == ticket.customer_id,
        )
        .order_by(desc(Order.placed_at))
        .limit(10)
    )
    orders_res = await db.execute(orders_stmt)
    orders = orders_res.scalars().all()

    # Courier Shipments for this customer or linked orders
    order_ids = [o.id for o in orders]
    shipments_stmt = (
        select(CourierShipment)
        .where(
            CourierShipment.tenant_id == auth_context.tenant.id,
            (CourierShipment.order_id.in_(order_ids)) if order_ids else (CourierShipment.recipient_phone == (customer.phone if customer else ''))
        )
        .order_by(desc(CourierShipment.created_at))
        .limit(10)
    )
    shipments_res = await db.execute(shipments_stmt)
    shipments = shipments_res.scalars().all()

    return {
        "conversation": {
            "id": conv.id,
            "channel": conv.channel,
            "status": conv.status,
            "owner_type": conv.owner_type,
            "last_message_at": conv.last_message_at,
            "created_at": conv.created_at,
        },
        "customer": {
            "id": customer.id if customer else None,
            "name": cust_user.full_name if cust_user else "Customer",
            "email": cust_user.email if cust_user else None,
            "phone": customer.phone if customer else None,
        } if customer else None,
        "ticket": {
            "id": ticket.id,
            "ticket_number": getattr(ticket, "ticket_number", str(ticket.id)[:8]),
            "subject": ticket.subject,
            "status": ticket.status,
            "priority": ticket.priority,
        },
        "messages": [
            {
                "id": m.id,
                "sender_type": m.sender_type,
                "sender_id": m.sender_id,
                "body": m.content,
                "created_at": m.created_at,
            }
            for m in messages
        ],
        "orders": [
            {
                "id": o.id,
                "order_number": o.order_number,
                "status": o.status,
                "financial_status": getattr(o, "financial_status", None),
                "fulfillment_status": getattr(o, "fulfillment_status", None),
                "total_amount": float(o.total_amount) if o.total_amount is not None else 0.0,
                "currency": o.currency,
                "ordered_at": o.placed_at,
            }
            for o in orders
        ],
        "shipments": [
            {
                "id": s.id,
                "provider": s.provider,
                "tracking_code": s.tracking_code,
                "consignment_id": s.consignment_id,
                "status": s.current_status,
                "delivery_fee": float(s.delivery_charge) if s.delivery_charge is not None else 0.0,
                "created_at": s.created_at,
            }
            for s in shipments
        ],
    }
