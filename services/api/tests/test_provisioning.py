import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.auth.oidc import VerifiedOIDCIdentity
from app.provisioning import (
    DevelopmentProvisioningRequest,
    ProvisioningDeniedError,
    provision_development_tenant,
)
from app.core.config import Settings


def request(**changes: object) -> DevelopmentProvisioningRequest:
    values: dict[str, object] = {
        "administrator_identity": VerifiedOIDCIdentity(
            issuer="https://identity.example/realm/development",
            subject="verified-development-subject",
            external_subject=(
                "oidc|https://identity.example/realm/development|verified-development-subject"
            ),
        ),
        "operator_reference": "authorized-local-operator",
        "environment": "test",
        "authorized": True,
    }
    values.update(changes)
    return DevelopmentProvisioningRequest(**values)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "changes",
    [
        {"authorized": False},
        {"environment": "production"},
        {"administrator_identity": VerifiedOIDCIdentity("", "", "")},
        {"operator_reference": ""},
    ],
)
def test_provisioning_requires_explicit_authorization(changes: dict[str, object]) -> None:
    with pytest.raises(ProvisioningDeniedError):
        from app.provisioning import validate_request

        validate_request(request(**changes))


@pytest.mark.asyncio
async def test_provisioning_is_atomic_audited_and_idempotent_with_rollback() -> None:
    engine = create_async_engine(Settings().migration_database_url)
    async with engine.connect() as connection:
        transaction = await connection.begin()
        try:
            first = await provision_development_tenant(connection, request())
            assert not first.tenant_created
            assert first.user_created and first.membership_created
            second = await provision_development_tenant(connection, request())
            assert second.tenant_id == first.tenant_id
            assert second.administrator_user_id == first.administrator_user_id
            assert not second.tenant_created and not second.user_created
            assert not second.membership_created
            assert await connection.scalar(
                text(
                    "SELECT count(*) FROM audit_events WHERE tenant_id=:tenant "
                    "AND action_type='development.tenant.provisioned' "
                    "AND actor_reference='authorized-local-operator'"
                ),
                {"tenant": first.tenant_id},
            ) == 1
        finally:
            await transaction.rollback()
    await engine.dispose()


@pytest.mark.asyncio
async def test_provisioning_does_not_weaken_forced_rls() -> None:
    engine = create_async_engine(Settings().migration_database_url)
    async with engine.connect() as connection:
        rows = (
            await connection.execute(
                text("""
                    SELECT relrowsecurity, relforcerowsecurity
                    FROM pg_class
                    WHERE relname = ANY(:tables)
                """),
                {"tables": [
                    "tenants", "tenant_memberships", "audit_events",
                    "voice_call_sessions", "voice_call_events",
                    "messaging_channel_accounts", "customer_conversations",
                    "conversation_messages", "messaging_webhook_events",
                ]},
            )
        ).all()
        assert len(rows) == 9
        assert all(enabled and forced for enabled, forced in rows)
    await engine.dispose()
