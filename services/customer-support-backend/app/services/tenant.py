import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ResourceConflictError, ResourceNotFoundError
from app.models.tenant import Tenant
from app.repositories.tenant import TenantRepository


TENANT_SLUG_CONSTRAINT = "ix_tenants_slug"


class TenantService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repository = TenantRepository(session)

    async def create_tenant(
        self,
        *,
        name: str,
        slug: str,
    ) -> Tenant:
        try:
            tenant = await self.repository.create(
                name=name,
                slug=slug,
            )
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            if TENANT_SLUG_CONSTRAINT not in str(exc):
                raise
            raise ResourceConflictError(
                "Tenant conflicts with existing data.",
            ) from exc

        return tenant

    async def get_tenant(
        self,
        tenant_id: uuid.UUID,
    ) -> Tenant:
        tenant = await self.repository.get_by_id(tenant_id)

        if tenant is None:
            raise ResourceNotFoundError("Tenant not found.")

        return tenant

    async def get_tenant_by_slug(
        self,
        slug: str,
    ) -> Tenant:
        tenant = await self.repository.get_by_slug(slug)

        if tenant is None:
            raise ResourceNotFoundError("Tenant not found.")

        return tenant
