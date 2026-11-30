import hashlib
import hmac
import json
import logging
import os
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import asyncpg
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from pydantic import SecretStr
from sqlalchemy import text

from app.api.dependencies import get_authentication_adapter
from app.api.messaging import get_whatsapp_client
from app.auth.keycloak import KeycloakOIDCAuthenticationAdapter
from app.core.config import Settings, get_settings
from app.core.security import AuthenticatedIdentity
from app.db.session import SessionFactory
from app.main import app
from app.messaging.whatsapp import WhatsAppSendResult
from app.messaging.whatsapp import WhatsAppAPIError

TENANT_A = UUID("a0000000-0000-0000-0000-000000000001")
TENANT_B = UUID("b0000000-0000-0000-0000-000000000002")
ADMIN_A = UUID("50000000-0000-0000-0000-000000000005")
AGENT_A = UUID("60000000-0000-0000-0000-000000000006")
AGENT_B = UUID("70000000-0000-0000-0000-000000000007")
ACCOUNT_A = UUID("80000000-0000-0000-0000-000000000008")
ACCOUNT_B = UUID("90000000-0000-0000-0000-000000000009")
AUTH_PRIVATE_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


class IdentityAdapter:
    def __init__(self, user_id: UUID) -> None:
        self.identity = AuthenticatedIdentity(str(user_id), user_id)

    async def authenticate(self, credential: str) -> AuthenticatedIdentity:
        return self.identity


class FakeWhatsAppClient:
    global_count = 0

    def __init__(self, configured: Settings) -> None:
        self.settings = configured
        self.calls: list[dict[str, object]] = []

    def validate_configuration(self) -> None:
        return None

    async def send(self, **values: object) -> WhatsAppSendResult:
        self.calls.append(values)
        type(self).global_count += 1
        return WhatsAppSendResult(f"wamid.out.{type(self).global_count}")


class AmbiguousWhatsAppClient(FakeWhatsAppClient):
    async def send(self, **values: object) -> WhatsAppSendResult:
        self.calls.append(values)
        raise WhatsAppAPIError(
            "Synthetic timeout",
            category="timeout",
            response_received=False,
            message_acceptance="unknown",
        )


def administrator_access_token() -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "iss": "https://identity.example/realms/techyhr-dev",
            "sub": "messaging-admin",
            "aud": "techyhr-api",
            "azp": "techyhr-local-admin",
            "iat": now,
            "exp": now + timedelta(minutes=5),
        },
        AUTH_PRIVATE_KEY,
        algorithm="RS256",
        headers={"kid": "messaging-test-key"},
    )


@pytest.fixture(scope="module", autouse=True)
async def seed_messaging() -> None:
    connection = await asyncpg.connect(os.environ["MIGRATION_DATABASE_URL"].replace("+asyncpg", ""))
    try:
        for tenant in (TENANT_A, TENANT_B):
            await connection.execute("SELECT set_config('app.tenant_id', $1, false)", str(tenant))
            await connection.execute("DELETE FROM whatsapp_outbound_deliveries WHERE tenant_id=$1", tenant)
            await connection.execute("DELETE FROM audit_events WHERE tenant_id=$1", tenant)
            await connection.execute("DELETE FROM ai_agent_decisions WHERE tenant_id=$1", tenant)
            await connection.execute("DELETE FROM ai_reply_drafts WHERE tenant_id=$1", tenant)
            await connection.execute("DELETE FROM ai_processing_jobs WHERE tenant_id=$1", tenant)
            await connection.execute("DELETE FROM messaging_webhook_events WHERE tenant_id=$1", tenant)
            await connection.execute("DELETE FROM conversation_messages WHERE tenant_id=$1", tenant)
            await connection.execute("DELETE FROM customer_conversations WHERE tenant_id=$1", tenant)
            await connection.execute("DELETE FROM messaging_channel_accounts WHERE tenant_id=$1", tenant)
            await connection.execute("DELETE FROM tenant_ai_settings WHERE tenant_id=$1", tenant)
        await connection.execute(
            "DELETE FROM tenant_memberships WHERE user_id = ANY($1::uuid[])",
            [ADMIN_A, AGENT_A, AGENT_B],
        )
        await connection.execute(
            "DELETE FROM users WHERE id = ANY($1::uuid[])",
            [ADMIN_A, AGENT_A, AGENT_B],
        )
        await connection.execute(
            "DELETE FROM tenants WHERE id = ANY($1::uuid[])",
            [TENANT_A, TENANT_B],
        )
        await connection.execute(
            """
            INSERT INTO tenants (id, slug, name, status) VALUES
              ($1, 'msg-tenant-a', 'Messaging A', 'active'),
              ($2, 'msg-tenant-b', 'Messaging B', 'active')
            ON CONFLICT (id) DO NOTHING
            """, TENANT_A, TENANT_B,
        )
        await connection.execute(
            """
            INSERT INTO users (id, external_subject, status) VALUES
              ($1, 'msg-admin-a', 'active'), ($2, 'msg-agent-a', 'active'),
              ($3, 'msg-agent-b', 'active') ON CONFLICT (id) DO NOTHING
            """, ADMIN_A, AGENT_A, AGENT_B,
        )
        for tenant, user, role in (
            (TENANT_A, ADMIN_A, "tenant_admin"),
            (TENANT_A, AGENT_A, "member"),
            (TENANT_B, AGENT_B, "member"),
        ):
            await connection.execute(
                """
                INSERT INTO tenant_memberships (id, tenant_id, user_id, role, status)
                VALUES ($1,$2,$3,$4,'active') ON CONFLICT (tenant_id,user_id) DO NOTHING
                """, uuid4(), tenant, user, role,
            )
        await connection.execute(
            """
            INSERT INTO messaging_channel_accounts
              (id, tenant_id, channel, external_account_id, business_account_id)
            VALUES ($1,$2,'whatsapp','111','waba-a'), ($3,$4,'whatsapp','222','waba-b')
            ON CONFLICT (channel, external_account_id) DO NOTHING
            """, ACCOUNT_A, TENANT_A, ACCOUNT_B, TENANT_B,
        )
    finally:
        await connection.close()


@pytest.fixture
def configured_settings() -> Settings:
    return Settings(
        environment="test", whatsapp_messaging_enabled=True, meta_app_id="app-id",
        meta_app_secret=SecretStr("app-secret"),
        whatsapp_access_token=SecretStr("access-token"),
        whatsapp_phone_number_id="111", whatsapp_business_account_id="waba-a",
        whatsapp_webhook_verify_token=SecretStr("verify-token"), whatsapp_api_version="v23.0",
    )


def signed(payload: dict[str, object]) -> tuple[bytes, dict[str, str]]:
    raw = json.dumps(payload, separators=(",", ":")).encode()
    digest = hmac.new(b"app-secret", raw, hashlib.sha256).hexdigest()
    return raw, {"X-Hub-Signature-256": f"sha256={digest}", "Content-Type": "application/json"}


def inbound(message_id: str = "wamid.in.1") -> dict[str, object]:
    now_ts = str(int(datetime.now(UTC).timestamp()))
    return {
        "object": "whatsapp_business_account",
        "entry": [{"changes": [{"field": "messages", "value": {
            "metadata": {"phone_number_id": "111"},
            "messages": [{"id": message_id, "from": "15550001111", "timestamp": now_ts,
                          "type": "text", "text": {"body": "Synthetic support question"}}],
        }}]}],
    }


@pytest.mark.asyncio
async def test_keycloak_authenticated_admin_is_tenant_scoped(client) -> None:
    async def resolve(external_subject: str) -> UUID | None:
        assert external_subject.endswith("|messaging-admin")
        return ADMIN_A

    adapter = KeycloakOIDCAuthenticationAdapter(
        Settings(
            environment="test",
            oidc_enabled=True,
            oidc_issuer="https://identity.example/realms/techyhr-dev",
            oidc_client_id="techyhr-local-admin",
            oidc_audience="techyhr-api",
        ),
        signing_key_resolver=lambda credential: AUTH_PRIVATE_KEY.public_key(),
        user_resolver=resolve,
    )
    app.dependency_overrides[get_authentication_adapter] = lambda: adapter
    headers = {"Authorization": f"Bearer {administrator_access_token()}"}
    try:
        own = await client.get(
            f"/api/v1/tenants/{TENANT_A}/messaging/conversations", headers=headers
        )
        other = await client.get(
            f"/api/v1/tenants/{TENANT_B}/messaging/conversations", headers=headers
        )
        assert own.status_code == 200
        assert other.status_code == 403
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_webhook_verification_signature_inbound_and_duplicate(
    client, configured_settings, caplog
) -> None:
    caplog.set_level(logging.INFO, logger="techyhr.security")
    app.dependency_overrides[get_settings] = lambda: configured_settings
    try:
        verify = await client.get(
            "/api/v1/webhooks/whatsapp",
            params={"hub.mode": "subscribe", "hub.verify_token": "verify-token", "hub.challenge": "12345"},
        )
        assert verify.status_code == 200 and verify.text == "12345"
        assert (await client.get("/api/v1/webhooks/whatsapp", params={"hub.mode":"subscribe","hub.verify_token":"bad","hub.challenge":"x"})).status_code == 403

        raw, headers = signed(inbound())
        first = await client.post("/api/v1/webhooks/whatsapp", content=raw, headers=headers)
        second = await client.post("/api/v1/webhooks/whatsapp", content=raw, headers=headers)
        assert first.status_code == 200
        assert first.json() == {
            "status": "accepted", "processed": 1, "duplicates": 0, "ignored": 0
        }
        assert second.status_code == 200
        assert second.json() == {
            "status": "accepted", "processed": 0, "duplicates": 1, "ignored": 0
        }
        connection = await asyncpg.connect(
            os.environ["MIGRATION_DATABASE_URL"].replace("+asyncpg", "")
        )
        try:
            job_count = await connection.fetchval(
                """
                SELECT count(*) FROM ai_processing_jobs AS job
                JOIN conversation_messages AS message
                  ON message.tenant_id=job.tenant_id
                 AND message.id=job.incoming_message_id
                WHERE message.provider_message_id='wamid.in.1'
                """
            )
        finally:
            await connection.close()
        assert job_count == 1
        missing = await client.post(
            "/api/v1/webhooks/whatsapp",
            content=raw,
            headers={"Content-Type": "application/json"},
        )
        malformed = await client.post(
            "/api/v1/webhooks/whatsapp",
            content=raw,
            headers={"X-Hub-Signature-256": "sha256=bad"},
        )
        wrong_secret = await client.post(
            "/api/v1/webhooks/whatsapp",
            content=raw,
            headers={"X-Hub-Signature-256": "sha256=" + "0" * 64},
        )
        assert missing.status_code == malformed.status_code == wrong_secret.status_code == 401
        diagnostic_messages = [record.getMessage() for record in caplog.records]
        assert any("reason=missing header_present=False" in value for value in diagnostic_messages)
        assert any("reason=malformed header_present=True" in value for value in diagnostic_messages)
        assert any("reason=mismatch header_present=True" in value for value in diagnostic_messages)
        assert not any("sha256=" in value for value in diagnostic_messages)
        processing_records = [
            record
            for record in caplog.records
            if record.name == "techyhr.security"
            and record.msg == (
                "whatsapp_webhook_processed processed=%d duplicates=%d ignored=%d"
            )
        ]
        assert [record.args for record in processing_records] == [(1, 0, 0), (0, 1, 0)]
        assert all(record.levelno == logging.INFO for record in processing_records)
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_tenant_api_assignment_permissions_lifecycle_and_send(client, configured_settings) -> None:
    fake = FakeWhatsAppClient(configured_settings)
    app.dependency_overrides[get_settings] = lambda: configured_settings
    app.dependency_overrides[get_whatsapp_client] = lambda: fake
    app.dependency_overrides[get_authentication_adapter] = lambda: IdentityAdapter(AGENT_A)
    headers = {"Authorization": "Bearer synthetic"}
    try:
        listed = await client.get(f"/api/v1/tenants/{TENANT_A}/messaging/conversations", headers=headers)
        assert listed.status_code == 200 and len(listed.json()) == 1
        conversation_id = listed.json()[0]["id"]
        assert (await client.get(f"/api/v1/tenants/{TENANT_B}/messaging/conversations", headers=headers)).status_code == 403
        denied = await client.post(
            f"/api/v1/tenants/{TENANT_A}/messaging/conversations/{conversation_id}/messages",
            headers=headers,
            json={"client_message_id":"client-0001","message_type":"text","body":"Synthetic reply"},
        )
        assert denied.status_code == 403

        app.dependency_overrides[get_authentication_adapter] = lambda: IdentityAdapter(ADMIN_A)
        assigned = await client.post(
            f"/api/v1/tenants/{TENANT_A}/messaging/conversations/{conversation_id}/assign",
            headers=headers, json={"agent_user_id": str(AGENT_A)},
        )
        assert assigned.status_code == 200

        app.dependency_overrides[get_authentication_adapter] = lambda: IdentityAdapter(AGENT_A)
        sent = await client.post(
            f"/api/v1/tenants/{TENANT_A}/messaging/conversations/{conversation_id}/messages",
            headers=headers,
            json={"client_message_id":"client-0001","message_type":"text","body":"Synthetic reply"},
        )
        assert sent.status_code == 201 and sent.json()["delivery_status"] == "sent"
        assert len(fake.calls) == 1
        repeated = await client.post(
            f"/api/v1/tenants/{TENANT_A}/messaging/conversations/{conversation_id}/messages",
            headers=headers,
            json={"client_message_id":"client-0001","message_type":"text","body":"Synthetic reply"},
        )
        assert repeated.status_code == 201 and len(fake.calls) == 1
        updated = await client.patch(
            f"/api/v1/tenants/{TENANT_A}/messaging/conversations/{conversation_id}/status",
            headers=headers, json={"status":"resolved"},
        )
        assert updated.status_code == 200
        history = await client.get(
            f"/api/v1/tenants/{TENANT_A}/messaging/conversations/{conversation_id}/messages",
            headers=headers,
        )
        assert history.status_code == 200 and len(history.json()) == 2
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_rls_and_out_of_order_status_are_safe(configured_settings, client) -> None:
    async with SessionFactory.begin() as session:
        await session.execute(text("SELECT set_config('app.tenant_id', :tenant, true)"), {"tenant": str(TENANT_B)})
        assert await session.scalar(text("SELECT count(*) FROM customer_conversations")) == 0
    with pytest.raises(Exception, match="row-level security"):
        async with SessionFactory.begin() as session:
            await session.execute(text("SELECT set_config('app.tenant_id', :tenant, true)"), {"tenant": str(TENANT_B)})
            await session.execute(
                text("""
                    INSERT INTO customer_conversations
                      (id, tenant_id, channel_account_id, channel, external_participant_id,
                       status, last_message_at)
                    VALUES (:id, :other, :account, 'whatsapp', '15550009999', 'open', now())
                """),
                {"id": uuid4(), "other": TENANT_A, "account": ACCOUNT_A},
            )

    status_payload = {
        "entry": [{"changes": [{"value": {
            "metadata": {"phone_number_id": "111"},
            "statuses": [{"id": "wamid.out.1", "status": "read", "timestamp": "1795046500"}],
        }}]}]
    }
    app.dependency_overrides[get_settings] = lambda: configured_settings
    try:
        raw, headers = signed(status_payload)
        assert (await client.post("/api/v1/webhooks/whatsapp", content=raw, headers=headers)).status_code == 200
        status_payload["entry"][0]["changes"][0]["value"]["statuses"][0].update(status="delivered", timestamp="1795046401")
        raw, headers = signed(status_payload)
        assert (await client.post("/api/v1/webhooks/whatsapp", content=raw, headers=headers)).status_code == 200
        async with SessionFactory.begin() as session:
            await session.execute(text("SELECT set_config('app.tenant_id', :tenant, true)"), {"tenant": str(TENANT_A)})
            assert await session.scalar(text("SELECT delivery_status FROM conversation_messages WHERE provider_message_id='wamid.out.1'")) == "read"
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_closed_window_requires_template(client, configured_settings) -> None:
    fake = FakeWhatsAppClient(configured_settings)
    app.dependency_overrides[get_whatsapp_client] = lambda: fake
    app.dependency_overrides[get_authentication_adapter] = lambda: IdentityAdapter(AGENT_A)
    headers = {"Authorization": "Bearer synthetic"}
    async with SessionFactory.begin() as session:
        await session.execute(text("SELECT set_config('app.tenant_id', :tenant, true)"), {"tenant": str(TENANT_A)})
        conversation_id = await session.scalar(text("SELECT id FROM customer_conversations LIMIT 1"))
        await session.execute(
            text("UPDATE customer_conversations SET last_customer_message_at=now()-interval '25 hours' WHERE id=:id"),
            {"id": conversation_id},
        )
    try:
        text_result = await client.post(
            f"/api/v1/tenants/{TENANT_A}/messaging/conversations/{conversation_id}/messages",
            headers=headers,
            json={"client_message_id":"closed-text-01","message_type":"text","body":"Late reply"},
        )
        assert text_result.status_code == 409 and len(fake.calls) == 0
        template = await client.post(
            f"/api/v1/tenants/{TENANT_A}/messaging/conversations/{conversation_id}/messages",
            headers=headers,
            json={"client_message_id":"closed-template-01","message_type":"template",
                  "template_name":"support_followup","template_language":"en_US"},
        )
        assert template.status_code == 201 and len(fake.calls) == 1
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_ambiguous_send_is_reserved_and_not_repeated(
    client, configured_settings
) -> None:
    fake = AmbiguousWhatsAppClient(configured_settings)
    app.dependency_overrides[get_whatsapp_client] = lambda: fake
    app.dependency_overrides[get_authentication_adapter] = lambda: IdentityAdapter(ADMIN_A)
    headers = {"Authorization": "Bearer synthetic"}
    async with SessionFactory.begin() as session:
        await session.execute(
            text("SELECT set_config('app.tenant_id', :tenant, true)"),
            {"tenant": str(TENANT_A)},
        )
        conversation_id = await session.scalar(
            text("SELECT id FROM customer_conversations ORDER BY created_at LIMIT 1")
        )
    route = f"/api/v1/tenants/{TENANT_A}/messaging/conversations/{conversation_id}/messages"
    payload = {
        "client_message_id": "ambiguous-template-0001",
        "message_type": "template",
        "template_name": "support_followup",
        "template_language": "en_US",
    }
    try:
        first = await client.post(route, headers=headers, json=payload)
        second = await client.post(route, headers=headers, json=payload)
        assert first.status_code == 502
        assert first.json()["category"] == "timeout"
        assert first.json()["message_acceptance"] == "unknown"
        assert second.status_code == 201
        assert second.json()["delivery_status"] == "queued"
        assert len(fake.calls) == 1
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_admin_initiates_one_private_audited_test_conversation(
    client, configured_settings
) -> None:
    route = f"/api/v1/tenants/{TENANT_A}/messaging/conversations/initiate-whatsapp-test"
    recipient = "15550007777"
    app.dependency_overrides[get_settings] = lambda: configured_settings
    app.dependency_overrides[get_authentication_adapter] = lambda: IdentityAdapter(ADMIN_A)
    try:
        invalid = await client.post(
            route,
            headers={"Authorization": "Bearer verified"},
            json={
                "recipient": "not-a-recipient",
                "confirmed_allowlisted_opted_in_test_recipient": True,
            },
        )
        unconfirmed = await client.post(
            route,
            headers={"Authorization": "Bearer verified"},
            json={
                "recipient": recipient,
                "confirmed_allowlisted_opted_in_test_recipient": False,
            },
        )
        first = await client.post(
            route,
            headers={"Authorization": "Bearer verified"},
            json={
                "recipient": recipient,
                "confirmed_allowlisted_opted_in_test_recipient": True,
            },
        )
        second = await client.post(
            route,
            headers={"Authorization": "Bearer verified"},
            json={
                "recipient": recipient,
                "confirmed_allowlisted_opted_in_test_recipient": True,
            },
        )
        assert invalid.status_code == 422
        assert unconfirmed.status_code == 422
        assert first.status_code == second.status_code == 200
        assert first.json()["created"] is True
        assert second.json()["created"] is False
        assert second.json()["conversation_id"] == first.json()["conversation_id"]

        async with SessionFactory.begin() as session:
            await session.execute(
                text("SELECT set_config('app.tenant_id', :tenant, true)"),
                {"tenant": str(TENANT_A)},
            )
            assert await session.scalar(
                text("""
                    SELECT count(*) FROM customer_conversations
                    WHERE tenant_id=:tenant AND external_participant_id=:recipient
                """),
                {"tenant": TENANT_A, "recipient": recipient},
            ) == 1
            audit = (
                await session.execute(
                    text("""
                        SELECT sanitized_metadata FROM audit_events
                        WHERE tenant_id=:tenant
                          AND action_type='development.whatsapp_test_conversation.initiated'
                          AND resource_id=:resource
                    """),
                    {
                        "tenant": TENANT_A,
                        "resource": first.json()["conversation_id"],
                    },
                )
            ).scalar_one()
            assert recipient not in json.dumps(audit)
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_conversation_initiation_requires_admin_and_cannot_cross_tenants(
    client, configured_settings
) -> None:
    payload = {
        "recipient": "15550008888",
        "confirmed_allowlisted_opted_in_test_recipient": True,
    }
    app.dependency_overrides[get_settings] = lambda: configured_settings
    try:
        app.dependency_overrides[get_authentication_adapter] = lambda: IdentityAdapter(AGENT_A)
        member = await client.post(
            f"/api/v1/tenants/{TENANT_A}/messaging/conversations/initiate-whatsapp-test",
            headers={"Authorization": "Bearer verified"},
            json=payload,
        )
        app.dependency_overrides[get_authentication_adapter] = lambda: IdentityAdapter(ADMIN_A)
        cross_tenant = await client.post(
            f"/api/v1/tenants/{TENANT_B}/messaging/conversations/initiate-whatsapp-test",
            headers={"Authorization": "Bearer verified"},
            json=payload,
        )
        assert member.status_code == 403
        assert cross_tenant.status_code == 403
    finally:
        app.dependency_overrides.clear()
