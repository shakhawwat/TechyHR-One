import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User, UserAuthProvider, UserIdentityKind, UserRole


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_id(
        self,
        user_id: uuid.UUID,
    ) -> User | None:
        return await self.session.get(User, user_id)

    async def get_by_email(
        self,
        email: str,
    ) -> User | None:
        statement = select(User).where(
            User.email == email.lower(),
        )

        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def get_by_firebase_uid(
        self,
        firebase_uid: str,
    ) -> User | None:
        statement = select(User).where(
            User.firebase_uid == firebase_uid,
        )

        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def exists_with_role(
        self,
        role: UserRole,
    ) -> bool:
        statement = select(User.id).where(User.role == role).limit(1)
        result = await self.session.execute(statement)
        return result.scalar_one_or_none() is not None

    async def create(
        self,
        *,
        email: str,
        hashed_password: str | None,
        full_name: str,
        role: UserRole,
        identity_kind: UserIdentityKind | None = None,
        auth_provider: UserAuthProvider = UserAuthProvider.LEGACY_PASSWORD,
        password_login_enabled: bool = True,
    ) -> User:
        resolved_identity_kind = identity_kind or (
            UserIdentityKind.CUSTOMER
            if role == UserRole.CUSTOMER
            else UserIdentityKind.STAFF
        )
        user = User(
            email=email.lower(),
            hashed_password=hashed_password,
            full_name=full_name,
            role=role,
            identity_kind=resolved_identity_kind,
            auth_provider=auth_provider,
            password_login_enabled=password_login_enabled,
        )

        self.session.add(user)
        await self.session.flush()
        await self.session.refresh(user)

        return user
