from dataclasses import dataclass
import json
import re
from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection


TECHY_FELLOW_TENANT_ID = UUID("33f45006-6d99-4934-a88c-3f8c11d8a27d")
TECHY_FELLOW_ADMIN_ID = UUID("1f4786a1-80b1-4941-8efe-f481c802f0d3")
TECHY_FELLOW_TENANT_SLUG = "techy-fellow-limited"


class ChannelProvisioningDeniedError(RuntimeError):
    pass


class ChannelProvisioningConflictError(RuntimeError):
    pass


@dataclass(frozen=True)
class WhatsAppChannelProvisioningRequest:
    tenant_id: UUID
    administrator_user_id: UUID
    phone_number_id: str
    business_account_id: str
    operator_reference: str
    environment: Literal["development", "test", "production"]
    authorized: bool


@dataclass(frozen=True)
class WhatsAppChannelProvisioningResult:
    channel_account_id: UUID
    created: bool


def validate_whatsapp_channel_request(request: WhatsAppChannelProvisioningRequest) -> None:
    if request.environment == "production":
        raise ChannelProvisioningDeniedError("Development channel provisioning is disabled in production")
    if not request.authorized:
        raise ChannelProvisioningDeniedError("Explicit local operator authorization is required")
    if request.tenant_id != TECHY_FELLOW_TENANT_ID:
        raise ChannelProvisioningDeniedError("Only the approved development tenant may be mapped")
    if request.administrator_user_id != TECHY_FELLOW_ADMIN_ID:
        raise ChannelProvisioningDeniedError("Approved tenant administrator is required")
    if not re.fullmatch(r"[0-9]{6,25}", request.phone_number_id):
        raise ChannelProvisioningDeniedError("WhatsApp Phone Number ID is invalid")
    if not re.fullmatch(r"[0-9]{6,25}", request.business_account_id):
        raise ChannelProvisioningDeniedError("WhatsApp Business Account ID is invalid")
    if not 3 <= len(request.operator_reference) <= 255 or any(
        ord(character) < 32 for character in request.operator_reference
    ):
        raise ChannelProvisioningDeniedError("A valid operator reference is required")


async def provision_whatsapp_channel(
    connection: AsyncConnection, request: WhatsAppChannelProvisioningRequest
) -> WhatsAppChannelProvisioningResult:
    """Create the approved development mapping in an authorized owner transaction."""
    validate_whatsapp_channel_request(request)
    if not connection.in_transaction():
        raise RuntimeError("Channel provisioning requires an active transaction")

    await connection.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:key))"),
        {"key": f"whatsapp:{request.phone_number_id}"},
    )
    tenant = (
        await connection.execute(
            text("SELECT slug, status FROM tenants WHERE id=:tenant FOR UPDATE"),
            {"tenant": request.tenant_id},
        )
    ).mappings().one_or_none()
    if tenant is None or tenant["slug"] != TECHY_FELLOW_TENANT_SLUG or tenant["status"] != "active":
        raise ChannelProvisioningDeniedError("Approved active development tenant was not found")

    resolved_tenant = await connection.scalar(
        text("SELECT resolve_whatsapp_tenant(:phone)"),
        {"phone": request.phone_number_id},
    )
    if resolved_tenant is not None and resolved_tenant != request.tenant_id:
        raise ChannelProvisioningConflictError(
            "WhatsApp Phone Number ID is already assigned to a different tenant"
        )

    await connection.execute(
        text("SELECT set_config('app.tenant_id', :tenant, true)"),
        {"tenant": str(request.tenant_id)},
    )
    membership = (
        await connection.execute(
            text("""
                SELECT role, status FROM tenant_memberships
                WHERE tenant_id=:tenant AND user_id=:administrator FOR UPDATE
            """),
            {"tenant": request.tenant_id, "administrator": request.administrator_user_id},
        )
    ).mappings().one_or_none()
    if membership is None or membership["role"] != "tenant_admin" or membership["status"] != "active":
        raise ChannelProvisioningDeniedError("Active tenant administrator membership is required")

    existing = (
        await connection.execute(
            text("""
                SELECT id, tenant_id, business_account_id
                FROM messaging_channel_accounts
                WHERE channel='whatsapp' AND external_account_id=:phone
                FOR UPDATE
            """),
            {"phone": request.phone_number_id},
        )
    ).mappings().one_or_none()
    if existing is not None:
        if (
            existing["tenant_id"] != request.tenant_id
            or existing["business_account_id"] != request.business_account_id
        ):
            raise ChannelProvisioningConflictError(
                "WhatsApp Phone Number ID is already assigned to a different mapping"
            )
        return WhatsAppChannelProvisioningResult(existing["id"], False)

    other_target_account = await connection.scalar(
        text("""
            SELECT id FROM messaging_channel_accounts
            WHERE tenant_id=:tenant AND channel='whatsapp' LIMIT 1
        """),
        {"tenant": request.tenant_id},
    )
    if other_target_account is not None:
        raise ChannelProvisioningConflictError(
            "Approved tenant already has a different WhatsApp mapping"
        )

    account_id = uuid4()
    await connection.execute(
        text("""
            INSERT INTO messaging_channel_accounts
              (id, tenant_id, channel, external_account_id, business_account_id)
            VALUES (:id, :tenant, 'whatsapp', :phone, :business)
        """),
        {
            "id": account_id,
            "tenant": request.tenant_id,
            "phone": request.phone_number_id,
            "business": request.business_account_id,
        },
    )
    await connection.execute(
        text("""
            INSERT INTO audit_events
              (id, tenant_id, actor_reference, action_type, resource_type,
               resource_id, outcome, sanitized_metadata)
            VALUES (:id, :tenant, :actor, 'development.whatsapp_channel.provisioned',
                    'messaging_channel_account', :resource, 'succeeded',
                    CAST(:metadata AS jsonb))
        """),
        {
            "id": uuid4(),
            "tenant": request.tenant_id,
            "actor": request.operator_reference,
            "resource": str(account_id),
            "metadata": json.dumps({"workflow": "step08s", "channel": "whatsapp"}),
        },
    )
    return WhatsAppChannelProvisioningResult(account_id, True)
