from pydantic import BaseModel, Field

from app.models.tenant import TenantMembershipRole, TenantStatus
from app.models.user import UserRole
from app.schemas.user import UserRead


class AccessTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class AuthenticatedUserResponse(BaseModel):
    user: UserRead


class FirebaseOwnerBootstrapRequest(BaseModel):
    full_name: str = Field(
        min_length=1,
        max_length=255,
    )


class UserPermissionsResponse(BaseModel):
    user_id: str
    role: UserRole
    permissions: list[str]


class TenantContextResponse(BaseModel):
    user_id: str
    tenant_id: str
    tenant_slug: str
    tenant_status: TenantStatus
    membership_id: str
    role: TenantMembershipRole
    permissions: list[str]


class TenantMembershipOptionResponse(BaseModel):
    tenant_id: str
    tenant_slug: str
    tenant_status: TenantStatus
    membership_id: str
    role: TenantMembershipRole
    permissions: list[str]


class TenantHandoffResponse(BaseModel):
    memberships: list[TenantMembershipOptionResponse]
    membership_count: int
    default_tenant_id: str | None = None
    requires_selection: bool
    no_workspace: bool
