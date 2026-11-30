import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ResourceConflictError, ResourceNotFoundError
from app.models.tenant import TenantMembership
from app.repositories.tenant_membership import TenantMembershipRepository


TENANT_MEMBERSHIP_UNIQUE_CONSTRAINT = "uq_tenant_memberships_tenant_user"


class TenantMembershipService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repository = TenantMembershipRepository(session)

    async def create_membership(
        self,
        *,
        tenant_id: uuid.UUID,
        user_id: uuid.UUID,
        role: object,
        is_active: bool = True,
    ) -> TenantMembership:
        try:
            membership = await self.repository.create(
                tenant_id=tenant_id,
                user_id=user_id,
                role=role,
                is_active=is_active,
            )
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            if TENANT_MEMBERSHIP_UNIQUE_CONSTRAINT not in str(exc):
                raise
            raise ResourceConflictError(
                "Tenant membership conflicts with existing data.",
            ) from exc

        return membership

    async def get_membership(
        self,
        *,
        tenant_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> TenantMembership:
        membership = await self.repository.get_membership(
            tenant_id=tenant_id,
            user_id=user_id,
        )

        if membership is None:
            raise ResourceNotFoundError("Tenant membership not found.")

        return membership

    async def list_active_memberships_for_user(
        self,
        user_id: uuid.UUID,
    ) -> list[TenantMembership]:
        return await self.repository.list_active_memberships_for_user(user_id)
