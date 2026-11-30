import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.platform_access import PlatformAccess, PlatformAccessRole


class PlatformAccessRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_user_id(
        self,
        user_id: uuid.UUID,
    ) -> PlatformAccess | None:
        result = await self.session.execute(
            select(PlatformAccess)
            .options(selectinload(PlatformAccess.user))
            .where(PlatformAccess.user_id == user_id)
        )
        return result.scalar_one_or_none()

    async def grant_platform_admin(
        self,
        *,
        user_id: uuid.UUID,
        granted_reason: str | None = None,
    ) -> PlatformAccess:
        access = await self.get_by_user_id(user_id)
        if access is None:
            access = PlatformAccess(
                user_id=user_id,
                role=PlatformAccessRole.PLATFORM_ADMIN,
                is_active=True,
                granted_reason=granted_reason,
            )
            self.session.add(access)
        else:
            access.role = PlatformAccessRole.PLATFORM_ADMIN
            access.is_active = True
            access.granted_reason = granted_reason

        await self.session.flush()
        await self.session.refresh(access)
        return access
