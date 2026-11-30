from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings


class AuthenticationRequiredError(Exception):
    """Raised when no verified external identity is available."""


class TenantAccessDeniedError(Exception):
    """Raised when the verified identity lacks active tenant membership."""


@dataclass(frozen=True)
class AuthenticatedIdentity:
    subject: str
    user_id: UUID


class AuthenticationAdapter(Protocol):
    async def authenticate(self, credential: str) -> AuthenticatedIdentity:
        """Validate an external credential and return a trusted identity."""


class UnconfiguredAuthenticationAdapter:
    async def authenticate(self, credential: str) -> AuthenticatedIdentity:
        raise AuthenticationRequiredError(
            "Production authentication adapter has not been configured"
        )


class TestIdentityInjector:
    """Identity injection that is deliberately unavailable outside automated tests."""

    def __init__(self, identity: AuthenticatedIdentity) -> None:
        if get_settings().environment != "test":
            raise RuntimeError("Test identity injection is disabled outside tests")
        self._identity = identity

    async def authenticate(self, credential: str) -> AuthenticatedIdentity:
        return self._identity


async def set_tenant_context(
    session: AsyncSession, *, tenant_id: UUID, identity: AuthenticatedIdentity
) -> None:
    """Set transaction-local RLS context after verifying active membership.

    The caller must already be inside a transaction. SET LOCAL prevents context from
    surviving a commit/rollback or leaking through a pooled connection.
    """
    if not session.in_transaction():
        raise RuntimeError("Tenant context requires an active transaction")

    await session.execute(
        text("SELECT set_config('app.tenant_id', :tenant_id, true)"),
        {"tenant_id": str(tenant_id)},
    )
    membership_id = await session.scalar(
        text(
            """
            SELECT membership.id
            FROM tenant_memberships AS membership
            JOIN tenants AS tenant ON tenant.id = membership.tenant_id
            WHERE membership.tenant_id = :tenant_id
              AND membership.user_id = :user_id
              AND membership.status = 'active'
              AND tenant.status = 'active'
            """
        ),
        {"tenant_id": tenant_id, "user_id": identity.user_id},
    )
    if membership_id is None:
        await session.execute(text("SELECT set_config('app.tenant_id', '', true)"))
        raise TenantAccessDeniedError("Active tenant membership is required")
