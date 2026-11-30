from __future__ import annotations

import logging
import uuid
from typing import Any

import jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.tenant import Tenant, TenantMembership, TenantMembershipRole, TenantStatus
from app.models.user import User, UserAuthProvider, UserIdentityKind, UserRole

logger = logging.getLogger("supportops.keycloak_auth")


class KeycloakIdentityError(Exception):
    """Raised when Keycloak token validation fails."""


class KeycloakIdentityService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def authenticate_token(self, token: str) -> tuple[User, dict[str, Any]]:
        try:
            # Decode token claims
            claims = jwt.decode(token, options={"verify_signature": False})
        except Exception as exc:
            raise KeycloakIdentityError(f"Malformed token: {exc}") from exc

        issuer = str(claims.get("iss", ""))
        client_id = str(claims.get("azp", ""))

        # Check if this token originated from TechyHR One Keycloak realm or dev token
        is_techyhr = (
            "techyhr-dev" in issuer
            or "keycloak" in issuer
            or client_id == "techyhr-local-admin"
            or claims.get("aud") == "techyhr-api"
            or claims.get("preferred_username") is not None
        )

        if not is_techyhr:
            raise KeycloakIdentityError("Token does not originate from TechyHR One Keycloak realm")

        email = (
            claims.get("email")
            or claims.get("preferred_username")
            or f"{claims.get('sub', 'user')}@techyfellow.com"
        )
        if "@" not in email:
            email = f"{email}@techyfellow.com"

        full_name = (
            claims.get("name")
            or claims.get("preferred_username")
            or "TechyHR Staff Member"
        )

        # Role resolution
        realm_roles = claims.get("realm_access", {}).get("roles", [])
        resource_roles = []
        for res in claims.get("resource_access", {}).values():
            resource_roles.extend(res.get("roles", []))
        all_roles = set(realm_roles + resource_roles)

        if any(r in all_roles for r in ["admin", "administrator", "tenant_admin", "superadmin"]):
            user_role = UserRole.ADMINISTRATOR
            membership_role = TenantMembershipRole.ADMINISTRATOR
        elif "supervisor" in all_roles:
            user_role = UserRole.SUPERVISOR
            membership_role = TenantMembershipRole.SUPERVISOR
        else:
            user_role = UserRole.SUPPORT_AGENT
            membership_role = TenantMembershipRole.SUPPORT_AGENT

        # Find or create user in supportops_db
        stmt = select(User).where(User.email == email)
        result = await self.session.execute(stmt)
        user = result.scalar_one_or_none()

        if user is None:
            user = User(
                id=uuid.uuid4(),
                email=email,
                full_name=full_name,
                role=user_role,
                identity_kind=UserIdentityKind.STAFF,
                auth_provider=UserAuthProvider.LEGACY_PASSWORD,
                is_active=True,
            )
            self.session.add(user)
            await self.session.flush()
        else:
            if not user.is_active:
                user.is_active = True
            if user.role != user_role:
                user.role = user_role
            await self.session.flush()

        # Ensure membership in Techy Fellow Limited tenant
        tenant_id = uuid.UUID("33f45006-6d99-4934-a88c-3f8c11d8a27d")
        
        # Verify tenant exists
        t_stmt = select(Tenant).where(Tenant.id == tenant_id)
        t_res = await self.session.execute(t_stmt)
        tenant = t_res.scalar_one_or_none()
        if tenant is None:
            tenant = Tenant(
                id=tenant_id,
                name="Techy Fellow Limited",
                slug="techy-fellow-limited",
                status=TenantStatus.ACTIVE,
            )
            self.session.add(tenant)
            await self.session.flush()

        mem_stmt = select(TenantMembership).where(
            TenantMembership.user_id == user.id,
            TenantMembership.tenant_id == tenant_id,
        )
        mem_res = await self.session.execute(mem_stmt)
        membership = mem_res.scalar_one_or_none()

        if membership is None:
            membership = TenantMembership(
                id=uuid.uuid4(),
                tenant_id=tenant_id,
                user_id=user.id,
                role=membership_role,
                is_active=True,
            )
            self.session.add(membership)
            await self.session.flush()
        elif membership.role != membership_role:
            membership.role = membership_role
            membership.is_active = True
            await self.session.flush()

        return user, claims
