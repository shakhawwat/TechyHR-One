import asyncio
import hashlib
import hmac
import json
import re
import socket
import urllib.error
import urllib.request
from dataclasses import dataclass
from enum import StrEnum
from typing import Callable

from app.core.config import Settings


class WhatsAppConfigurationError(RuntimeError):
    pass


class WhatsAppAPIError(RuntimeError):
    def __init__(
        self,
        message: str,
        *,
        category: str,
        status_code: int | None = None,
        provider_code: int | None = None,
        provider_subcode: int | None = None,
        response_received: bool,
        message_acceptance: str,
    ) -> None:
        super().__init__(message)
        self.category = category
        self.status_code = status_code
        self.provider_code = provider_code
        self.provider_subcode = provider_subcode
        self.response_received = response_received
        self.message_acceptance = message_acceptance


class WebhookSignatureStatus(StrEnum):
    VALID = "valid"
    MISSING = "missing"
    MALFORMED = "malformed"
    MISMATCH = "mismatch"


def diagnose_webhook_signature(
    raw_body: bytes, signature: str | None, secret: str
) -> WebhookSignatureStatus:
    if not signature:
        return WebhookSignatureStatus.MISSING
    if not re.fullmatch(r"sha256=[0-9a-f]{64}", signature):
        return WebhookSignatureStatus.MALFORMED
    expected = "sha256=" + hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature, expected):
        return WebhookSignatureStatus.MISMATCH
    return WebhookSignatureStatus.VALID


def validate_webhook_signature(raw_body: bytes, signature: str | None, secret: str) -> bool:
    return diagnose_webhook_signature(
        raw_body, signature, secret
    ) is WebhookSignatureStatus.VALID


@dataclass(frozen=True)
class WhatsAppSendResult:
    provider_message_id: str


class WhatsAppCloudClient:
    def __init__(
        self,
        settings: Settings,
        *,
        urlopen: Callable[..., object] = urllib.request.urlopen,
    ) -> None:
        self.settings = settings
        self._urlopen = urlopen

    def _credentials(self) -> tuple[str, str, str]:
        if not self.settings.whatsapp_messaging_enabled:
            raise WhatsAppConfigurationError("WhatsApp messaging is disabled")
        token = self.settings.whatsapp_access_token
        phone_id = self.settings.whatsapp_phone_number_id
        version = self.settings.whatsapp_api_version
        if (
            token is None
            or not phone_id
            or not self.settings.meta_app_id
            or self.settings.meta_app_secret is None
            or not self.settings.whatsapp_business_account_id
        ):
            raise WhatsAppConfigurationError("WhatsApp credentials are incomplete")
        if not re.fullmatch(r"v\d+\.\d+", version):
            raise WhatsAppConfigurationError("WhatsApp API version is invalid")
        return token.get_secret_value(), phone_id, version

    def validate_configuration(self) -> None:
        self._credentials()

    @staticmethod
    def _safe_meta_codes(raw: bytes) -> tuple[int | None, int | None]:
        try:
            error = json.loads(raw).get("error", {})
            code = error.get("code")
            subcode = error.get("error_subcode")
            return (
                code if isinstance(code, int) else None,
                subcode if isinstance(subcode, int) else None,
            )
        except (json.JSONDecodeError, UnicodeDecodeError, AttributeError):
            return None, None

    async def send(
        self,
        *,
        recipient: str,
        message_type: str,
        body: str | None,
        template_name: str | None,
        template_language: str | None,
    ) -> WhatsAppSendResult:
        token, phone_id, version = self._credentials()
        payload: dict[str, object] = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": recipient,
            "type": message_type,
        }
        if message_type == "text":
            payload["text"] = {"preview_url": False, "body": body}
        elif message_type == "template":
            payload["template"] = {
                "name": template_name,
                "language": {"code": template_language},
            }
        else:
            raise ValueError("Unsupported outbound message type")

        request = urllib.request.Request(
            f"https://graph.facebook.com/{version}/{phone_id}/messages",
            data=json.dumps(payload).encode(),
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
                "User-Agent": "TechyHR-One/0.1",
            },
            method="POST",
        )

        def execute() -> WhatsAppSendResult:
            try:
                with self._urlopen(
                    request, timeout=self.settings.whatsapp_request_timeout_seconds
                ) as response:
                    raw = response.read(1024 * 1024 + 1)
                    if len(raw) > 1024 * 1024:
                        raise WhatsAppAPIError(
                            "Meta response exceeded safe size",
                            category="response_too_large",
                            response_received=True,
                            message_acceptance="unknown",
                        )
                    result = json.loads(raw)
            except urllib.error.HTTPError as exc:
                raw_error = exc.read(1024 * 1024 + 1)
                code, subcode = self._safe_meta_codes(raw_error[: 1024 * 1024])
                if exc.code == 429:
                    category = "rate_limited"
                elif exc.code >= 500:
                    category = "provider_server_error"
                else:
                    category = "http_rejection"
                raise WhatsAppAPIError(
                    "Meta rejected the WhatsApp request",
                    category=category,
                    status_code=exc.code,
                    provider_code=code,
                    provider_subcode=subcode,
                    response_received=True,
                    message_acceptance=(
                        "rejected" if 400 <= exc.code < 500 else "unknown"
                    ),
                ) from exc
            except urllib.error.URLError as exc:
                is_timeout = isinstance(exc.reason, (socket.timeout, TimeoutError))
                raise WhatsAppAPIError(
                    "Meta WhatsApp request failed",
                    category="timeout" if is_timeout else "connection_error",
                    response_received=False,
                    message_acceptance="unknown",
                ) from exc
            except (socket.timeout, TimeoutError) as exc:
                raise WhatsAppAPIError(
                    "Meta WhatsApp request timed out",
                    category="timeout",
                    response_received=False,
                    message_acceptance="unknown",
                ) from exc
            except (json.JSONDecodeError, UnicodeDecodeError) as exc:
                raise WhatsAppAPIError(
                    "Meta returned malformed JSON",
                    category="malformed_response",
                    response_received=True,
                    message_acceptance="unknown",
                ) from exc
            try:
                message_id = result["messages"][0]["id"]
                if not isinstance(message_id, str) or not message_id:
                    raise TypeError
            except (KeyError, IndexError, TypeError) as exc:
                raise WhatsAppAPIError(
                    "Meta returned an invalid send response",
                    category="malformed_response",
                    response_received=True,
                    message_acceptance="unknown",
                ) from exc
            return WhatsAppSendResult(message_id)

        try:
            return await asyncio.wait_for(
                asyncio.to_thread(execute), self.settings.whatsapp_request_timeout_seconds
            )
        except TimeoutError as exc:
            raise WhatsAppAPIError(
                "Meta WhatsApp request timed out",
                category="timeout",
                response_received=False,
                message_acceptance="unknown",
            ) from exc
