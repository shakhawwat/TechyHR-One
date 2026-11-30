import uuid
from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import Depends, HTTPException, Request, status

from app.core.dependencies import CurrentUser, DatabaseSession
from app.models.tenant import (
    Tenant,
    TenantMembership,
    TenantMembershipRole,
    TenantStatus,
)
from app.models.user import User
from app.repositories.tenant import TenantRepository
from app.repositories.tenant_membership import TenantMembershipRepository


TENANT_ID_HEADER = "x-tenant-id"
TENANT_SLUG_HEADER = "x-tenant-slug"


@dataclass(frozen=True)
class AuthContext:
    user: User
    tenant: Tenant
    membership: TenantMembership
    role: TenantMembershipRole


def tenant_authorization_exception(
    detail: str = "You do not have permission in this tenant.",
) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail=detail,
    )


def tenant_not_found_exception() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Tenant not found.",
    )


async def _resolve_requested_tenant_id(
    request: Request,
    session: DatabaseSession,
    current_user: User,
) -> uuid.UUID:
    tenant_id_header = request.headers.get(TENANT_ID_HEADER)
    tenant_slug_header = request.headers.get(TENANT_SLUG_HEADER)

    if tenant_id_header and tenant_slug_header:
        raise tenant_authorization_exception(
            "Specify either X-Tenant-ID or X-Tenant-Slug, not both.",
        )

    if tenant_id_header:
        try:
            return uuid.UUID(tenant_id_header)
        except ValueError as exc:
            raise tenant_not_found_exception() from exc

    if tenant_slug_header:
        tenant = await TenantRepository(session).get_by_slug(
            tenant_slug_header,
        )
        if tenant is None:
            raise tenant_not_found_exception()
        return tenant.id

    memberships = await TenantMembershipRepository(
        session,
    ).list_active_memberships_for_user(current_user.id)
    active_memberships = [
        membership
        for membership in memberships
        if membership.tenant.status == TenantStatus.ACTIVE
    ]

    if not active_memberships:
        raise tenant_authorization_exception(
            "Authenticated user has no active tenant memberships.",
        )

    if len(active_memberships) > 1:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Active tenant selection required. Send X-Tenant-ID or "
                "X-Tenant-Slug for tenant-scoped operations."
            ),
        )

    return active_memberships[0].tenant_id


async def get_current_auth_context(
    request: Request,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> AuthContext:
    if getattr(request.state, "auth_scope", "staff") == "customer_portal":
        raise tenant_authorization_exception(
            "Customer portal tokens cannot authorize tenant staff operations.",
        )

    tenant_id = await _resolve_requested_tenant_id(
        request,
        session,
        current_user,
    )
    membership = await TenantMembershipRepository(session).get_membership(
        tenant_id=tenant_id,
        user_id=current_user.id,
    )

    if membership is None:
        raise tenant_authorization_exception(
            "Authenticated user is not a member of this tenant.",
        )

    if not membership.is_active:
        raise tenant_authorization_exception(
            "Tenant membership is inactive.",
        )

    tenant = membership.tenant
    if tenant.status != TenantStatus.ACTIVE:
        raise tenant_authorization_exception(
            "Tenant is inactive.",
        )

    context = AuthContext(
        user=current_user,
        tenant=tenant,
        membership=membership,
        role=membership.role,
    )
    request.state.auth_context = context
    request.state.tenant = tenant
    request.state.tenant_membership = membership

    return context


TenantAuthContext = Annotated[
    AuthContext,
    Depends(get_current_auth_context),
]


def require_tenant_roles(
    *allowed_roles: TenantMembershipRole,
) -> Callable[..., Coroutine[Any, Any, AuthContext]]:
    allowed_role_set = set(allowed_roles)

    async def role_dependency(
        auth_context: TenantAuthContext,
    ) -> AuthContext:
        if auth_context.role not in allowed_role_set:
            allowed_values = ", ".join(
                sorted(role.value for role in allowed_role_set)
            )
            raise tenant_authorization_exception(
                "This tenant operation requires one of the following roles: "
                f"{allowed_values}.",
            )

        return auth_context

    return role_dependency


TenantStaffContext = Annotated[
    AuthContext,
    Depends(
        require_tenant_roles(
            TenantMembershipRole.SUPPORT_AGENT,
            TenantMembershipRole.SUPERVISOR,
            TenantMembershipRole.ADMINISTRATOR,
        )
    ),
]

TenantSupervisorContext = Annotated[
    AuthContext,
    Depends(
        require_tenant_roles(
            TenantMembershipRole.SUPERVISOR,
            TenantMembershipRole.ADMINISTRATOR,
        )
    ),
]

TenantAdministratorContext = Annotated[
    AuthContext,
    Depends(
        require_tenant_roles(
            TenantMembershipRole.ADMINISTRATOR,
        )
    ),
]
