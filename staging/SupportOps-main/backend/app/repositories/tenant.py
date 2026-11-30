import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.tenant import Tenant


class TenantRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_id(
        self,
        tenant_id: uuid.UUID,
    ) -> Tenant | None:
        return await self.session.get(Tenant, tenant_id)

    async def get_by_slug(
        self,
        slug: str,
    ) -> Tenant | None:
        statement = select(Tenant).where(
            Tenant.slug == slug.strip().lower(),
        )

        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def create(
        self,
        *,
        name: str,
        slug: str,
    ) -> Tenant:
        tenant = Tenant(
            name=name,
            slug=slug.strip().lower(),
        )

        self.session.add(tenant)
        await self.session.flush()
        await self.session.refresh(tenant)

        return tenant
