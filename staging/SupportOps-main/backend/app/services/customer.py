import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    BusinessRuleError,
    ResourceConflictError,
    ResourceNotFoundError,
)
from app.models.customer import Customer
from app.models.tenant import LEGACY_TENANT_ID
from app.models.user import UserRole
from app.repositories.customer import CustomerRepository
from app.repositories.user import UserRepository
from app.schemas.customer import CustomerCreate, CustomerUpdate


class CustomerService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repository = CustomerRepository(session)
        self.user_repository = UserRepository(session)

    async def create_customer(
        self,
        payload: CustomerCreate,
        *,
        tenant_id: uuid.UUID = LEGACY_TENANT_ID,
    ) -> Customer:
        user = await self.user_repository.get_by_id(payload.user_id)

        if user is None:
            raise ResourceNotFoundError("User not found.")

        if user.role != UserRole.CUSTOMER:
            raise BusinessRuleError(
                "Only users with the customer role can have a customer profile.",
            )

        existing_customer = await self.repository.get_by_user_id_for_tenant(
            user_id=payload.user_id,
            tenant_id=tenant_id,
        )

        if existing_customer is not None:
            raise ResourceConflictError(
                "This user already has a customer profile.",
            )

        if payload.external_customer_id is not None:
            external_match = await self.repository.get_by_external_id_for_tenant(
                external_customer_id=payload.external_customer_id,
                tenant_id=tenant_id,
            )

            if external_match is not None:
                raise ResourceConflictError(
                    "A customer with this external customer ID already exists.",
                )

        customer = await self.repository.create(
            tenant_id=tenant_id,
            user_id=payload.user_id,
            external_customer_id=payload.external_customer_id,
            phone=payload.phone,
            metadata_json=payload.metadata_json,
        )

        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ResourceConflictError(
                "Customer profile conflicts with existing data.",
            ) from exc

        return customer

    async def get_customer(
        self,
        customer_id: uuid.UUID,
    ) -> Customer:
        customer = await self.repository.get_by_id(customer_id)

        if customer is None:
            raise ResourceNotFoundError("Customer not found.")

        return customer

    async def get_customer_for_tenant(
        self,
        *,
        customer_id: uuid.UUID,
        tenant_id: uuid.UUID,
    ) -> Customer:
        customer = await self.repository.get_by_id_for_tenant(
            customer_id=customer_id,
            tenant_id=tenant_id,
        )

        if customer is None:
            raise ResourceNotFoundError("Customer not found.")

        return customer

    async def get_customer_by_user(
        self,
        user_id: uuid.UUID,
    ) -> Customer:
        customer = await self.repository.get_by_user_id(user_id)

        if customer is None:
            raise ResourceNotFoundError("Customer not found.")

        return customer

    async def get_customer_by_user_for_tenant(
        self,
        *,
        user_id: uuid.UUID,
        tenant_id: uuid.UUID,
    ) -> Customer:
        customer = await self.repository.get_by_user_id_for_tenant(
            user_id=user_id,
            tenant_id=tenant_id,
        )

        if customer is None:
            raise ResourceNotFoundError("Customer not found.")

        return customer

    async def update_customer(
        self,
        customer_id: uuid.UUID,
        payload: CustomerUpdate,
        *,
        tenant_id: uuid.UUID,
    ) -> Customer:
        customer = await self.get_customer_for_tenant(
            customer_id=customer_id,
            tenant_id=tenant_id,
        )

        if payload.external_customer_id is not None:
            external_match = await self.repository.get_by_external_id_for_tenant(
                external_customer_id=payload.external_customer_id,
                tenant_id=tenant_id,
            )

            if (
                external_match is not None
                and external_match.id != customer.id
            ):
                raise ResourceConflictError(
                    "A customer with this external customer ID already exists.",
                )

        customer = await self.repository.update(
            customer,
            external_customer_id=payload.external_customer_id,
            phone=payload.phone,
            risk_flag=payload.risk_flag,
            metadata_json=payload.metadata_json,
        )

        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ResourceConflictError(
                "Customer profile conflicts with existing data.",
            ) from exc

        return customer
