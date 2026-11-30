import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    BusinessRuleError,
    ResourceConflictError,
    ResourceNotFoundError,
)
from app.core.security import hash_password
from app.models.tenant import (
    LEGACY_TENANT_ID,
    TenantMembership,
    TenantMembershipRole,
)
from app.models.user import User, UserAuthProvider, UserIdentityKind, UserRole
from app.repositories.user import UserRepository
from app.schemas.user import UserCreate, UserUpdate


class UserService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repository = UserRepository(session)

    async def create_user(
        self,
        payload: UserCreate,
    ) -> User:
        existing_user = await self.repository.get_by_email(
            payload.email,
        )

        if existing_user is not None:
            raise ResourceConflictError(
                "A user with this email already exists.",
            )

        user = await self.repository.create(
            email=str(payload.email),
            hashed_password=hash_password(payload.password),
            full_name=payload.full_name.strip(),
            role=payload.role,
            identity_kind=(
                UserIdentityKind.CUSTOMER
                if payload.role == UserRole.CUSTOMER
                else UserIdentityKind.STAFF
            ),
            auth_provider=UserAuthProvider.LEGACY_PASSWORD,
            password_login_enabled=True,
        )
        membership = TenantMembership(
            tenant_id=LEGACY_TENANT_ID,
            user_id=user.id,
            role=TenantMembershipRole(payload.role.value),
            is_active=user.is_active,
        )
        self.session.add(membership)

        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ResourceConflictError(
                "A user with this email already exists.",
            ) from exc

        return user

    async def create_portal_customer_user(
        self,
        *,
        email: str,
        full_name: str,
    ) -> User:
        existing_user = await self.repository.get_by_email(email)
        if existing_user is not None:
            raise ResourceConflictError(
                "A user with this email already exists.",
            )

        user = await self.repository.create(
            email=email,
            hashed_password=None,
            full_name=full_name.strip(),
            role=UserRole.CUSTOMER,
            identity_kind=UserIdentityKind.CUSTOMER,
            auth_provider=UserAuthProvider.CUSTOMER_PORTAL,
            password_login_enabled=False,
        )

        try:
            await self.session.flush()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ResourceConflictError(
                "A user with this email already exists.",
            ) from exc

        return user

    async def list_users(self, *, tenant_id: uuid.UUID) -> list[User]:
        result = await self.session.execute(
            select(User)
            .join(TenantMembership, TenantMembership.user_id == User.id)
            .where(TenantMembership.tenant_id == tenant_id)
            .order_by(User.created_at.desc(), User.id.desc())
        )
        return list(result.scalars().all())

    async def get_user(
        self,
        user_id: uuid.UUID,
        *,
        tenant_id: uuid.UUID,
    ) -> User:
        result = await self.session.execute(
            select(User)
            .join(TenantMembership, TenantMembership.user_id == User.id)
            .where(
                User.id == user_id,
                TenantMembership.tenant_id == tenant_id,
            )
        )
        user = result.scalar_one_or_none()

        if user is None:
            raise ResourceNotFoundError(
                "User not found.",
            )

        return user

    async def update_user(
        self,
        user_id: uuid.UUID,
        payload: UserUpdate,
        *,
        tenant_id: uuid.UUID,
    ) -> User:
        user = await self.get_user(user_id, tenant_id=tenant_id)
        membership_result = await self.session.execute(
            select(TenantMembership).where(
                TenantMembership.tenant_id == tenant_id,
                TenantMembership.user_id == user_id,
            )
        )
        membership = membership_result.scalar_one_or_none()

        if payload.full_name is not None:
            user.full_name = payload.full_name.strip()

        if payload.role is not None:
            user.role = payload.role
            if membership is not None:
                membership.role = TenantMembershipRole(payload.role.value)

        if payload.is_active is not None:
            user.is_active = payload.is_active
            if membership is not None:
                membership.is_active = payload.is_active

        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ResourceConflictError(
                "A user with this email already exists.",
            ) from exc

        await self.session.refresh(user)
        return user


def ensure_user_create_allowed(
    *,
    actor_role: TenantMembershipRole,
    requested_role: UserRole,
) -> None:
    if actor_role == TenantMembershipRole.ADMINISTRATOR:
        return

    if (
        actor_role == TenantMembershipRole.SUPERVISOR
        and requested_role == UserRole.SUPPORT_AGENT
    ):
        return

    raise BusinessRuleError(
        "You do not have permission to create a user with this role.",
    )
