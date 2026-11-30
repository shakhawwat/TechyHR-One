from __future__ import annotations

from dataclasses import dataclass
from ipaddress import ip_address
from urllib.parse import urlparse

import httpx

from app.core.config import Settings


class OIDCConfigurationError(RuntimeError):
    pass


class OIDCIdentityVerificationError(RuntimeError):
    pass


@dataclass(frozen=True)
class VerifiedOIDCIdentity:
    issuer: str
    subject: str
    external_subject: str


def _is_loopback(hostname: str | None) -> bool:
    if hostname == "localhost":
        return True
    try:
        return bool(hostname and ip_address(hostname).is_loopback)
    except ValueError:
        return False


def _validate_provider_url(url: str, *, environment: str) -> str:
    parsed = urlparse(url)
    if (
        not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
    ):
        raise OIDCConfigurationError("OIDC provider URL is invalid")
    if parsed.scheme == "https":
        return url
    if environment != "production" and parsed.scheme == "http" and _is_loopback(parsed.hostname):
        return url
    raise OIDCConfigurationError("OIDC provider URLs require HTTPS (except local development)")


def issuer_qualified_subject(issuer: str, subject: str) -> str:
    value = f"oidc|{issuer}|{subject}"
    if len(value) > 255:
        raise OIDCIdentityVerificationError("Issuer-qualified OIDC subject is too long")
    return value


class OIDCUserInfoVerifier:
    """Verify an access token with a configured OIDC provider.

    Discovery binds the UserInfo endpoint to the exact configured issuer. The
    provider validates the token; no unverified token claims are trusted locally.
    """

    def __init__(
        self,
        settings: Settings,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        if not settings.oidc_enabled or not settings.oidc_issuer:
            raise OIDCConfigurationError("OIDC authentication is not configured")
        self._environment = settings.environment
        self._issuer = _validate_provider_url(
            settings.oidc_issuer.rstrip("/"), environment=settings.environment
        )
        self._timeout = settings.oidc_request_timeout_seconds
        self._transport = transport

    async def verify_access_token(self, access_token: str) -> VerifiedOIDCIdentity:
        if not access_token or any(character.isspace() for character in access_token):
            raise OIDCIdentityVerificationError("A valid OIDC access token is required")
        discovery_url = f"{self._issuer}/.well-known/openid-configuration"
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout,
                follow_redirects=False,
                transport=self._transport,
            ) as client:
                discovery = await client.get(discovery_url)
                discovery.raise_for_status()
                metadata = discovery.json()
                if metadata.get("issuer") != self._issuer:
                    raise OIDCIdentityVerificationError("OIDC discovery issuer mismatch")
                userinfo_url = _validate_provider_url(
                    str(metadata.get("userinfo_endpoint", "")),
                    environment=self._environment,
                )
                response = await client.get(
                    userinfo_url,
                    headers={"Authorization": f"Bearer {access_token}"},
                )
                if response.status_code != 200:
                    raise OIDCIdentityVerificationError("OIDC provider rejected the access token")
                claims = response.json()
        except OIDCIdentityVerificationError:
            raise
        except (httpx.HTTPError, ValueError, TypeError, OIDCConfigurationError) as exc:
            raise OIDCIdentityVerificationError("OIDC identity verification failed") from exc

        subject = claims.get("sub")
        if not isinstance(subject, str) or not subject or len(subject) > 200:
            raise OIDCIdentityVerificationError("OIDC UserInfo response has no valid subject")
        return VerifiedOIDCIdentity(
            issuer=self._issuer,
            subject=subject,
            external_subject=issuer_qualified_subject(self._issuer, subject),
        )
