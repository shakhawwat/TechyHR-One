from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.channel_provisioning import (
    TECHY_FELLOW_ADMIN_ID,
    TECHY_FELLOW_TENANT_ID,
    ChannelProvisioningConflictError,
    ChannelProvisioningDeniedError,
    WhatsAppChannelProvisioningRequest,
    provision_whatsapp_channel,
    validate_whatsapp_channel_request,
)
from app.core.config import Settings


def request(**changes: object) -> WhatsAppChannelProvisioningRequest:
    values: dict[str, object] = {
        "tenant_id": TECHY_FELLOW_TENANT_ID,
        "administrator_user_id": TECHY_FELLOW_ADMIN_ID,
        "phone_number_id": "999999999999999",
        "business_account_id": "888888888888888",
        "operator_reference": "authorized-local-operator",
        "environment": "test",
        "authorized": True,
    }
    values.update(changes)
    return WhatsAppChannelProvisioningRequest(**values)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "changes",
    [
        {"authorized": False},
        {"environment": "production"},
        {"phone_number_id": "not-a-phone-id"},
        {"business_account_id": "not-a-business-id"},
        {"tenant_id": UUID("00000000-0000-0000-0000-000000000001")},
        {"administrator_user_id": UUID("00000000-0000-0000-0000-000000000001")},
        {"operator_reference": ""},
    ],
)
def test_channel_provisioning_rejects_unauthorized_or_invalid_requests(
    changes: dict[str, object],
) -> None:
    with pytest.raises(ChannelProvisioningDeniedError):
        validate_whatsapp_channel_request(request(**changes))


@pytest.mark.asyncio
async def test_channel_mapping_is_audited_resolvable_and_idempotent() -> None:
    settings = Settings()
    configured_request = request(
        phone_number_id=settings.whatsapp_phone_number_id,
        business_account_id=settings.whatsapp_business_account_id,
    )
    engine = create_async_engine(settings.migration_database_url)
    async with engine.connect() as connection:
        transaction = await connection.begin()
        try:
            first = await provision_whatsapp_channel(connection, configured_request)
            second = await provision_whatsapp_channel(connection, configured_request)
            assert first.created is False
            assert second.created is False
            assert second.channel_account_id == first.channel_account_id
            assert await connection.scalar(
                text("SELECT resolve_whatsapp_tenant(:phone)"),
                {"phone": configured_request.phone_number_id},
            ) == TECHY_FELLOW_TENANT_ID
            assert await connection.scalar(
                text("""
                    SELECT count(*) FROM audit_events
                    WHERE tenant_id=:tenant
                      AND action_type='development.whatsapp_channel.provisioned'
                      AND resource_id=:resource
                """),
                {"tenant": TECHY_FELLOW_TENANT_ID, "resource": str(first.channel_account_id)},
            ) >= 1
        finally:
            await transaction.rollback()
    await engine.dispose()


@pytest.mark.asyncio
async def test_phone_mapping_cannot_cross_tenants() -> None:
    engine = create_async_engine(Settings().migration_database_url)
    other_tenant = uuid4()
    phone = "777777777777777"
    async with engine.connect() as connection:
        transaction = await connection.begin()
        try:
            await connection.execute(
                text("INSERT INTO tenants (id,slug,name,status) VALUES (:id,:slug,:name,'active')"),
                {"id": other_tenant, "slug": f"mapping-test-{other_tenant}", "name": "Mapping Test"},
            )
            await connection.execute(
                text("SELECT set_config('app.tenant_id', :tenant, true)"),
                {"tenant": str(other_tenant)},
            )
            await connection.execute(
                text("""
                    INSERT INTO messaging_channel_accounts
                      (id,tenant_id,channel,external_account_id,business_account_id)
                    VALUES (:id,:tenant,'whatsapp',:phone,'666666666666666')
                """),
                {"id": uuid4(), "tenant": other_tenant, "phone": phone},
            )
            with pytest.raises(ChannelProvisioningConflictError):
                await provision_whatsapp_channel(
                    connection, request(phone_number_id=phone)
                )
        finally:
            await transaction.rollback()
    await engine.dispose()
