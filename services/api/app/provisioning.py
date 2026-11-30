from dataclasses import dataclass
import json
from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from app.auth.oidc import VerifiedOIDCIdentity


TENANT_NAME = "Techy Fellow Limited"
TENANT_SLUG = "techy-fellow-limited"


class ProvisioningDeniedError(RuntimeError):
    pass


class ProvisioningConflictError(RuntimeError):
    pass


@dataclass(frozen=True)
class DevelopmentProvisioningRequest:
    administrator_identity: VerifiedOIDCIdentity
    operator_reference: str
    environment: Literal["development", "test", "production"]
    authorized: bool


@dataclass(frozen=True)
class DevelopmentProvisioningResult:
    tenant_id: UUID
    administrator_user_id: UUID
    tenant_created: bool
    user_created: bool
    membership_created: bool


def validate_request(request: DevelopmentProvisioningRequest) -> None:
    if request.environment == "production":
        raise ProvisioningDeniedError("Development provisioning is disabled in production")
    if not request.authorized:
        raise ProvisioningDeniedError("Explicit local operator authorization is required")
    for label, value in (
        ("administrator external subject", request.administrator_identity.external_subject),
        ("operator reference", request.operator_reference),
    ):
        if not 3 <= len(value) <= 255 or any(ord(character) < 32 for character in value):
            raise ProvisioningDeniedError(f"A valid {label} is required")


async def provision_development_tenant(
    connection: AsyncConnection, request: DevelopmentProvisioningRequest
) -> DevelopmentProvisioningResult:
    """Provision the single approved development organization in one transaction.

    The caller must supply a migration-owner connection with an active transaction.
    This function is intentionally not exposed through FastAPI.
    """
    validate_request(request)
    if not connection.in_transaction():
        raise RuntimeError("Provisioning requires an active transaction")

    await connection.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:slug))"), {"slug": TENANT_SLUG}
    )
    tenant = (
        await connection.execute(
            text("SELECT id, name, status FROM tenants WHERE slug=:slug FOR UPDATE"),
            {"slug": TENANT_SLUG},
        )
    ).mappings().one_or_none()
    tenant_created = False
    if tenant is None:
        tenant_id = uuid4()
        await connection.execute(
            text("""
                INSERT INTO tenants (id, slug, name, status)
                VALUES (:id, :slug, :name, 'active')
            """),
            {"id": tenant_id, "slug": TENANT_SLUG, "name": TENANT_NAME},
        )
        tenant_created = True
    else:
        if tenant["name"] != TENANT_NAME or tenant["status"] != "active":
            raise ProvisioningConflictError("Existing tenant slug requires manual review")
        tenant_id = tenant["id"]

    user = (
        await connection.execute(
            text("SELECT id, status FROM users WHERE external_subject=:subject FOR UPDATE"),
            {"subject": request.administrator_identity.external_subject},
        )
    ).mappings().one_or_none()
    user_created = False
    if user is None:
        user_id = uuid4()
        await connection.execute(
            text("""
                INSERT INTO users (id, external_subject, status)
                VALUES (:id, :subject, 'active')
            """),
            {"id": user_id, "subject": request.administrator_identity.external_subject},
        )
        user_created = True
    else:
        if user["status"] != "active":
            raise ProvisioningConflictError("Administrator identity is disabled")
        user_id = user["id"]

    await connection.execute(
        text("SELECT set_config('app.tenant_id', :tenant, true)"),
        {"tenant": str(tenant_id)},
    )
    membership = (
        await connection.execute(
            text("""
                SELECT id, role, status FROM tenant_memberships
                WHERE tenant_id=:tenant AND user_id=:user FOR UPDATE
            """),
            {"tenant": tenant_id, "user": user_id},
        )
    ).mappings().one_or_none()
    membership_created = False
    if membership is None:
        await connection.execute(
            text("""
                INSERT INTO tenant_memberships
                  (id, tenant_id, user_id, role, status)
                VALUES (:id, :tenant, :user, 'tenant_admin', 'active')
            """),
            {"id": uuid4(), "tenant": tenant_id, "user": user_id},
        )
        membership_created = True
    elif membership["role"] != "tenant_admin" or membership["status"] != "active":
        raise ProvisioningConflictError("Existing membership requires manual review")

    changes = [
        name
        for name, changed in (
            ("tenant", tenant_created),
            ("user", user_created),
            ("membership", membership_created),
        )
        if changed
    ]
    if changes:
        await connection.execute(
            text("""
                INSERT INTO audit_events
                  (id, tenant_id, actor_reference, action_type, resource_type,
                   resource_id, outcome, sanitized_metadata)
                VALUES (:id, :tenant, :actor, 'development.tenant.provisioned',
                        'tenant', :resource, 'succeeded',
                        CAST(:metadata AS jsonb))
            """),
            {
                "id": uuid4(),
                "tenant": tenant_id,
                "actor": request.operator_reference,
                "resource": str(tenant_id),
                "metadata": json.dumps({"workflow": "step08r", "changes": changes}),
            },
        )

    return DevelopmentProvisioningResult(
        tenant_id=tenant_id,
        administrator_user_id=user_id,
        tenant_created=tenant_created,
        user_created=user_created,
        membership_created=membership_created,
    )
