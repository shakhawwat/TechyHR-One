import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.tenant import TenantMembership


class TenantMembershipRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_membership(
        self,
        *,
        tenant_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> TenantMembership | None:
        statement = (
            select(TenantMembership)
            .options(selectinload(TenantMembership.tenant))
            .where(
                TenantMembership.tenant_id == tenant_id,
                TenantMembership.user_id == user_id,
            )
        )

        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def list_active_memberships_for_user(
        self,
        user_id: uuid.UUID,
    ) -> list[TenantMembership]:
        statement = (
            select(TenantMembership)
            .options(selectinload(TenantMembership.tenant))
            .where(
                TenantMembership.user_id == user_id,
                TenantMembership.is_active.is_(True),
            )
            .order_by(TenantMembership.created_at)
        )

        result = await self.session.execute(statement)
        return list(result.scalars().all())

    async def create(
        self,
        *,
        tenant_id: uuid.UUID,
        user_id: uuid.UUID,
        role: object,
        is_active: bool,
    ) -> TenantMembership:
        membership = TenantMembership(
            tenant_id=tenant_id,
            user_id=user_id,
            role=role,
            is_active=is_active,
        )

        self.session.add(membership)
        await self.session.flush()
        await self.session.refresh(membership)

        return membership
