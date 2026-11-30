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
from app.schemas.customer import (
    CustomerCreate,
    CustomerRead,
    CustomerUpdate,
)
from app.services.customer import CustomerService


router = APIRouter(
    prefix="/customers",
    tags=["Customers"],
)

DatabaseSession = Annotated[
    AsyncSession,
    Depends(get_db_session),
]


@router.post(
    "",
    response_model=CustomerRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_customer(
    payload: CustomerCreate,
    session: DatabaseSession,
    auth_context: TenantAdministratorContext,
) -> CustomerRead:
    customer = await CustomerService(session).create_customer(
        payload,
        tenant_id=auth_context.tenant.id,
    )
    return CustomerRead.model_validate(customer)


@router.get(
    "/by-user/{user_id}",
    response_model=CustomerRead,
)
async def get_customer_by_user(
    user_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantAuthContext,
) -> CustomerRead:
    customer = await CustomerService(
        session,
    ).get_customer_by_user_for_tenant(
        user_id=user_id,
        tenant_id=auth_context.tenant.id,
    )

    ensure_customer_read_access(
        auth_context.user,
        customer,
        role=auth_context.role,
    )

    return CustomerRead.model_validate(customer)


@router.get(
    "/{customer_id}",
    response_model=CustomerRead,
)
async def get_customer(
    customer_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantAuthContext,
) -> CustomerRead:
    customer = await CustomerService(session).get_customer_for_tenant(
        customer_id=customer_id,
        tenant_id=auth_context.tenant.id,
    )

    ensure_customer_read_access(
        auth_context.user,
        customer,
        role=auth_context.role,
    )

    return CustomerRead.model_validate(customer)


@router.patch(
    "/{customer_id}",
    response_model=CustomerRead,
)
async def update_customer(
    customer_id: uuid.UUID,
    payload: CustomerUpdate,
    session: DatabaseSession,
    auth_context: TenantAdministratorContext,
) -> CustomerRead:
    customer = await CustomerService(session).update_customer(
        customer_id,
        payload,
        tenant_id=auth_context.tenant.id,
    )

    return CustomerRead.model_validate(customer)
