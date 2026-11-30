from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import (
    create_access_token,
    verify_password,
)
from app.models.user import User
from app.repositories.user import UserRepository


class InvalidCredentialsError(Exception):
    """Raised when login credentials cannot be authenticated."""


class InactiveUserError(Exception):
    """Raised when an inactive user attempts authentication."""


class AuthService:
    def __init__(self, session: AsyncSession) -> None:
        self.repository = UserRepository(session)

    async def authenticate_user(
        self,
        *,
        email: str,
        password: str,
    ) -> User:
        user = await self.repository.get_by_email(email)

        if user is None:
            raise InvalidCredentialsError(
                "Incorrect email or password.",
            )

        if not user.password_login_enabled or user.hashed_password is None:
            raise InvalidCredentialsError(
                "Incorrect email or password.",
            )

        if not verify_password(
            password,
            user.hashed_password,
        ):
            raise InvalidCredentialsError(
                "Incorrect email or password.",
            )

        if not user.is_active:
            raise InactiveUserError(
                "This user account is inactive.",
            )

        return user

    async def create_login_token(
        self,
        *,
        email: str,
        password: str,
    ) -> tuple[str, int]:
        user = await self.authenticate_user(
            email=email,
            password=password,
        )

        return create_access_token(
            user_id=user.id,
            role=user.role.value,
        )
