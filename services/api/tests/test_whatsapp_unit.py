import hashlib
import hmac
import io
import json
import socket
import urllib.error

import pytest
from pydantic import SecretStr

from app.core.config import Settings
from app.messaging.whatsapp import (
    WebhookSignatureStatus,
    WhatsAppAPIError,
    WhatsAppCloudClient,
    WhatsAppConfigurationError,
    diagnose_webhook_signature,
    validate_webhook_signature,
)
from app.middleware import WebhookQueryRedactionMiddleware


class FakeResponse:
    def __init__(self, body: object) -> None:
        self.body = json.dumps(body).encode()

    def __enter__(self):
        return self

    def __exit__(self, *_: object) -> None:
        return None

    def read(self, _: int) -> bytes:
        return self.body


def settings(**changes: object) -> Settings:
    values: dict[str, object] = {
        "environment": "test",
        "whatsapp_messaging_enabled": True,
        "meta_app_id": "app-id",
        "meta_app_secret": SecretStr("app-secret"),
        "whatsapp_access_token": SecretStr("access-token"),
        "whatsapp_phone_number_id": "111",
        "whatsapp_business_account_id": "business-id",
        "whatsapp_webhook_verify_token": SecretStr("verify-token"),
        "whatsapp_api_version": "v23.0",
    }
    values.update(changes)
    return Settings(**values)


def test_webhook_signature_validation() -> None:
    raw = b'{"object":"whatsapp_business_account"}'
    signature = "sha256=" + hmac.new(b"app-secret", raw, hashlib.sha256).hexdigest()
    assert validate_webhook_signature(raw, signature, "app-secret")
    assert not validate_webhook_signature(raw + b"x", signature, "app-secret")
    assert not validate_webhook_signature(raw, None, "app-secret")


@pytest.mark.parametrize(
    ("signature", "secret", "body", "expected"),
    [
        (None, "app-secret", b"payload", WebhookSignatureStatus.MISSING),
        ("sha256=bad", "app-secret", b"payload", WebhookSignatureStatus.MALFORMED),
        ("sha1=" + "0" * 40, "app-secret", b"payload", WebhookSignatureStatus.MALFORMED),
        ("sha256=" + "0" * 64, "app-secret", b"payload", WebhookSignatureStatus.MISMATCH),
    ],
)
def test_webhook_signature_failure_diagnostics(
    signature: str | None,
    secret: str,
    body: bytes,
    expected: WebhookSignatureStatus,
) -> None:
    assert diagnose_webhook_signature(body, signature, secret) is expected


def test_wrong_secret_and_tampered_body_are_rejected() -> None:
    raw = b'{"test":true}'
    signature = "sha256=" + hmac.new(b"correct-secret", raw, hashlib.sha256).hexdigest()
    assert diagnose_webhook_signature(
        raw, signature, "wrong-secret"
    ) is WebhookSignatureStatus.MISMATCH
    assert diagnose_webhook_signature(
        raw + b" ", signature, "correct-secret"
    ) is WebhookSignatureStatus.MISMATCH


@pytest.mark.asyncio
async def test_webhook_verification_query_is_removed_from_access_log_scope() -> None:
    captured: dict[str, object] = {}

    async def downstream(scope, receive, send) -> None:
        captured["query_string"] = scope["query_string"]
        captured["state"] = scope["state"]

    middleware = WebhookQueryRedactionMiddleware(downstream)
    scope = {
        "type": "http",
        "method": "GET",
        "path": "/api/v1/webhooks/whatsapp",
        "query_string": (
            b"hub.mode=subscribe&hub.verify_token=private-token&hub.challenge=private-challenge"
        ),
    }

    async def receive():
        return {"type": "http.disconnect"}

    async def send(message) -> None:
        return None

    await middleware(scope, receive, send)  # type: ignore[arg-type]
    assert captured["query_string"] == b""
    stored = captured["state"]
    assert stored["whatsapp_verification_query"]["hub.verify_token"] == "private-token"


@pytest.mark.asyncio
async def test_outbound_text_and_template_payloads() -> None:
    requests = []

    def send(request, **_: object):
        requests.append(request)
        return FakeResponse({"messages": [{"id": "wamid.mock"}]})

    client = WhatsAppCloudClient(settings(), urlopen=send)
    result = await client.send(
        recipient="15550001111", message_type="text", body="Synthetic support reply",
        template_name=None, template_language=None,
    )
    assert result.provider_message_id == "wamid.mock"
    body = json.loads(requests[0].data)
    assert body["text"] == {"preview_url": False, "body": "Synthetic support reply"}
    assert requests[0].full_url == "https://graph.facebook.com/v23.0/111/messages"

    await client.send(
        recipient="15550001111", message_type="template", body=None,
        template_name="support_followup", template_language="en_US",
    )
    assert json.loads(requests[1].data)["template"]["name"] == "support_followup"


@pytest.mark.asyncio
async def test_disabled_invalid_token_and_meta_failures() -> None:
    disabled = WhatsAppCloudClient(settings(whatsapp_messaging_enabled=False))
    with pytest.raises(WhatsAppConfigurationError, match="disabled"):
        await disabled.send(
            recipient="1", message_type="text", body="x",
            template_name=None, template_language=None,
        )

    missing = WhatsAppCloudClient(settings(whatsapp_access_token=None))
    with pytest.raises(WhatsAppConfigurationError, match="incomplete"):
        await missing.send(
            recipient="1", message_type="text", body="x",
            template_name=None, template_language=None,
        )

    def unauthorized(*_: object, **__: object):
        raise urllib.error.HTTPError("url", 401, "unauthorized", {}, io.BytesIO(b"secret"))

    with pytest.raises(WhatsAppAPIError) as raised:
        await WhatsAppCloudClient(settings(), urlopen=unauthorized).send(
            recipient="1", message_type="text", body="x",
            template_name=None, template_language=None,
        )
    assert raised.value.status_code == 401
    assert "secret" not in str(raised.value)


def test_secrets_are_masked() -> None:
    value = repr(settings())
    assert "access-token" not in value
    assert "app-secret" not in value


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("http_status", "expected_category", "expected_acceptance"),
    [
        (400, "http_rejection", "rejected"),
        (401, "http_rejection", "rejected"),
        (403, "http_rejection", "rejected"),
        (429, "rate_limited", "rejected"),
        (500, "provider_server_error", "unknown"),
    ],
)
async def test_meta_http_failure_is_safely_classified(
    http_status: int, expected_category: str, expected_acceptance: str
) -> None:
    error_body = json.dumps({
        "error": {
            "message": "sensitive provider detail",
            "code": 131000,
            "error_subcode": 2494010,
        }
    }).encode()

    def reject(*_: object, **__: object):
        raise urllib.error.HTTPError(
            "url", http_status, "provider failure", {}, io.BytesIO(error_body)
        )

    with pytest.raises(WhatsAppAPIError) as raised:
        await WhatsAppCloudClient(settings(), urlopen=reject).send(
            recipient="15550001111", message_type="template", body=None,
            template_name="support_followup", template_language="en_US",
        )
    error = raised.value
    assert error.status_code == http_status
    assert error.category == expected_category
    assert error.provider_code == 131000
    assert error.provider_subcode == 2494010
    assert error.response_received is True
    assert error.message_acceptance == expected_acceptance
    assert "sensitive provider detail" not in str(error)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("failure", "expected_category"),
    [
        (socket.timeout(), "timeout"),
        (urllib.error.URLError(ConnectionRefusedError()), "connection_error"),
    ],
)
async def test_meta_transport_failure_is_ambiguous(
    failure: Exception, expected_category: str
) -> None:
    def fail(*_: object, **__: object):
        raise failure

    with pytest.raises(WhatsAppAPIError) as raised:
        await WhatsAppCloudClient(settings(), urlopen=fail).send(
            recipient="15550001111", message_type="template", body=None,
            template_name="support_followup", template_language="en_US",
        )
    assert raised.value.category == expected_category
    assert raised.value.response_received is False
    assert raised.value.message_acceptance == "unknown"
