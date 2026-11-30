from collections.abc import AsyncIterator
from dataclasses import dataclass
from functools import lru_cache
from uuid import UUID

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import (
    AuthenticatedIdentity,
    AuthenticationAdapter,
    AuthenticationRequiredError,
    TenantAccessDeniedError,
    UnconfiguredAuthenticationAdapter,
    set_tenant_context,
)
from app.db.session import get_session
from app.auth.keycloak import KeycloakOIDCAuthenticationAdapter
from app.core.config import get_settings

bearer = HTTPBearer(auto_error=False)


@lru_cache
def get_authentication_adapter() -> AuthenticationAdapter:
    settings = get_settings()
    if settings.oidc_enabled and settings.oidc_audience:
        return KeycloakOIDCAuthenticationAdapter(settings)
    return UnconfiguredAuthenticationAdapter()


@dataclass(frozen=True)
class TenantRequestContext:
    tenant_id: UUID
    identity: AuthenticatedIdentity
    role: str
    session: AsyncSession


async def get_tenant_context(
    tenant_id: UUID,
    credential: HTTPAuthorizationCredentials | None = Depends(bearer),
    adapter: AuthenticationAdapter = Depends(get_authentication_adapter),
    session: AsyncSession = Depends(get_session),
) -> AsyncIterator[TenantRequestContext]:
    if credential is None or credential.scheme.casefold() != "bearer":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Authentication required")
    try:
        identity = await adapter.authenticate(credential.credentials)
        async with session.begin():
            await set_tenant_context(session, tenant_id=tenant_id, identity=identity)
            role = await session.scalar(
                text("""
                    SELECT role FROM tenant_memberships
                    WHERE tenant_id=:tenant AND user_id=:user AND status='active'
                """),
                {"tenant": tenant_id, "user": identity.user_id},
            )
            if role is None:
                raise TenantAccessDeniedError
            yield TenantRequestContext(tenant_id, identity, str(role), session)
    except AuthenticationRequiredError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Authentication required") from exc
    except TenantAccessDeniedError as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Tenant access denied") from exc
