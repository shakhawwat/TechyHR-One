import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authorization import (
    ensure_customer_read_access,
)
from app.core.database import get_db_session
from app.core.tenant_context import (
    TenantAdministratorContext,
    TenantAuthContext,
)
from app.schemas.order import OrderCreate, OrderRead, OrderUpdate
from app.services.customer import CustomerService
from app.services.order import OrderService


router = APIRouter(
    prefix="/orders",
    tags=["Orders"],
)

DatabaseSession = Annotated[
    AsyncSession,
    Depends(get_db_session),
]


@router.post(
    "",
    response_model=OrderRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_order(
    payload: OrderCreate,
    session: DatabaseSession,
    auth_context: TenantAdministratorContext,
) -> OrderRead:
    order = await OrderService(session).create_order(
        payload,
        tenant_id=auth_context.tenant.id,
    )
    return OrderRead.model_validate(order)


@router.get(
    "/verify/public",
)
async def verify_order_public(
    order_number: str,
    email: str,
    session: DatabaseSession,
):
    from fastapi import HTTPException
    from app.models.customer import Customer
    from app.models.user import User
    from sqlalchemy import select

    from app.models.tenant import LEGACY_TENANT_ID

    order = await OrderService(session).get_order_by_number_for_tenant(
        order_number=order_number,
        tenant_id=LEGACY_TENANT_ID,
    )
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found.")

    stmt = select(Customer).where(Customer.id == order.customer_id)
    res = await session.execute(stmt)
    customer = res.scalar_one_or_none()
    if customer is None:
        raise HTTPException(status_code=404, detail="Customer not found.")

    stmt_user = select(User).where(User.id == customer.user_id)
    res_user = await session.execute(stmt_user)
    user = res_user.scalar_one_or_none()
    if user is None or user.email.lower() != email.lower().strip():
        raise HTTPException(
            status_code=400,
            detail="The order does not belong to the specified customer.",
        )

    order_read = OrderRead.model_validate(order)
    return {
        "customer_name": user.full_name,
        "order": order_read.model_dump(),
    }



@router.get(
    "/by-number/{order_number}",
    response_model=OrderRead,
)
async def get_order_by_number(
    order_number: str,
    session: DatabaseSession,
    auth_context: TenantAuthContext,
) -> OrderRead:
    order = await OrderService(session).get_order_by_number_for_tenant(
        order_number=order_number,
        tenant_id=auth_context.tenant.id,
    )

    customer = await CustomerService(session).get_customer_for_tenant(
        customer_id=order.customer_id,
        tenant_id=auth_context.tenant.id,
    )

    ensure_customer_read_access(
        auth_context.user,
        customer,
        role=auth_context.role,
    )

    return OrderRead.model_validate(order)


@router.get(
    "/customer/{customer_id}",
    response_model=list[OrderRead],
)
async def list_customer_orders(
    customer_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantAuthContext,
) -> list[OrderRead]:
    customer = await CustomerService(session).get_customer_for_tenant(
        customer_id=customer_id,
        tenant_id=auth_context.tenant.id,
    )

    ensure_customer_read_access(
        auth_context.user,
        customer,
        role=auth_context.role,
    )

    orders = await OrderService(session).list_customer_orders(
        customer_id,
        tenant_id=auth_context.tenant.id,
    )

    return [
        OrderRead.model_validate(order)
        for order in orders
    ]


@router.get(
    "/{order_id}",
    response_model=OrderRead,
)
async def get_order(
    order_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantAuthContext,
) -> OrderRead:
    order = await OrderService(session).get_order_for_tenant(
        order_id=order_id,
        tenant_id=auth_context.tenant.id,
    )

    customer = await CustomerService(session).get_customer_for_tenant(
        customer_id=order.customer_id,
        tenant_id=auth_context.tenant.id,
    )

    ensure_customer_read_access(
        auth_context.user,
        customer,
        role=auth_context.role,
    )

    return OrderRead.model_validate(order)


@router.patch(
    "/{order_id}",
    response_model=OrderRead,
)
async def update_order(
    order_id: uuid.UUID,
    payload: OrderUpdate,
    session: DatabaseSession,
    auth_context: TenantAdministratorContext,
) -> OrderRead:
    order = await OrderService(session).update_order(
        order_id,
        payload,
        tenant_id=auth_context.tenant.id,
    )

    return OrderRead.model_validate(order)
