import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.customer import Customer


class CustomerRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_id(
        self,
        customer_id: uuid.UUID,
    ) -> Customer | None:
        return await self.session.get(Customer, customer_id)

    async def get_by_id_for_tenant(
        self,
        *,
        customer_id: uuid.UUID,
        tenant_id: uuid.UUID,
    ) -> Customer | None:
        statement = select(Customer).where(
            Customer.id == customer_id,
            Customer.tenant_id == tenant_id,
        )

        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def get_by_user_id(
        self,
        user_id: uuid.UUID,
    ) -> Customer | None:
        statement = select(Customer).where(
            Customer.user_id == user_id,
        )

        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def get_by_user_id_for_tenant(
        self,
        *,
        user_id: uuid.UUID,
        tenant_id: uuid.UUID,
    ) -> Customer | None:
        statement = select(Customer).where(
            Customer.user_id == user_id,
            Customer.tenant_id == tenant_id,
        )

        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def get_by_external_id(
        self,
        external_customer_id: str,
    ) -> Customer | None:
        statement = select(Customer).where(
            Customer.external_customer_id == external_customer_id,
        )

        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def get_by_external_id_for_tenant(
        self,
        *,
        external_customer_id: str,
        tenant_id: uuid.UUID,
    ) -> Customer | None:
        statement = select(Customer).where(
            Customer.external_customer_id == external_customer_id,
            Customer.tenant_id == tenant_id,
        )

        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def create(
        self,
        *,
        tenant_id: uuid.UUID,
        user_id: uuid.UUID,
        external_customer_id: str | None,
        phone: str | None,
        metadata_json: dict[str, Any],
    ) -> Customer:
        customer = Customer(
            tenant_id=tenant_id,
            user_id=user_id,
            external_customer_id=external_customer_id,
            phone=phone,
            metadata_json=metadata_json,
        )

        self.session.add(customer)
        await self.session.flush()
        await self.session.refresh(customer)

        return customer

    async def update(
        self,
        customer: Customer,
        *,
        external_customer_id: str | None,
        phone: str | None,
        risk_flag: bool | None,
        metadata_json: dict[str, Any] | None,
    ) -> Customer:
        if external_customer_id is not None:
            customer.external_customer_id = external_customer_id

        if phone is not None:
            customer.phone = phone

        if risk_flag is not None:
            customer.risk_flag = risk_flag

        if metadata_json is not None:
            customer.metadata_json = metadata_json

        await self.session.flush()
        await self.session.refresh(customer)

        return customer
