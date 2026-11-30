from pydantic import BaseModel, EmailStr, Field

from app.models.user import UserAuthProvider, UserIdentityKind, UserRole
from app.schemas.common import EntitySchema


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(
        min_length=8,
        max_length=128,
    )
    full_name: str = Field(
        min_length=2,
        max_length=255,
    )
    role: UserRole = UserRole.CUSTOMER


class UserUpdate(BaseModel):
    full_name: str | None = Field(
        default=None,
        min_length=2,
        max_length=255,
    )
    role: UserRole | None = None
    is_active: bool | None = None


class UserRead(EntitySchema):
    email: EmailStr
    full_name: str
    role: UserRole
    identity_kind: UserIdentityKind
    auth_provider: UserAuthProvider
    password_login_enabled: bool
    is_active: bool
