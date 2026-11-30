import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.staff_invitation import StaffInvitation, StaffInvitationStatus


class StaffInvitationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_id(self, invitation_id: uuid.UUID) -> StaffInvitation | None:
        return await self.session.get(StaffInvitation, invitation_id)

    async def get_by_token_hash(self, token_hash: str) -> StaffInvitation | None:
        result = await self.session.execute(
            select(StaffInvitation)
            .options(selectinload(StaffInvitation.tenant))
            .where(StaffInvitation.token_hash == token_hash)
        )
        return result.scalar_one_or_none()

    async def list_for_tenant(self, tenant_id: uuid.UUID) -> list[StaffInvitation]:
        result = await self.session.execute(
            select(StaffInvitation)
            .where(StaffInvitation.tenant_id == tenant_id)
            .order_by(StaffInvitation.created_at.desc(), StaffInvitation.id.desc())
        )
        return list(result.scalars().all())

    async def get_active_for_email(
        self,
        *,
        tenant_id: uuid.UUID,
        email: str,
        now: datetime,
    ) -> StaffInvitation | None:
        result = await self.session.execute(
            select(StaffInvitation)
            .where(
                StaffInvitation.tenant_id == tenant_id,
                StaffInvitation.invited_email == email.lower(),
                StaffInvitation.status == StaffInvitationStatus.PENDING,
                StaffInvitation.expires_at > now,
            )
            .order_by(StaffInvitation.created_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()
