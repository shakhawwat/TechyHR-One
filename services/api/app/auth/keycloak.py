from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any
from urllib.parse import unquote, urlparse
from uuid import UUID

import httpx
import jwt
from jwt import PyJWKClient
from sqlalchemy import text

from app.auth.oidc import issuer_qualified_subject
from app.core.config import Settings
from app.core.security import AuthenticatedIdentity, AuthenticationRequiredError
from app.db.session import SessionFactory


UserResolver = Callable[[str], Awaitable[UUID | None]]
SigningKeyResolver = Callable[[str], Any]


def _validate_path(path: str) -> str:
    if not path.startswith("/") or "//" in path or "\\" in path:
        raise AuthenticationRequiredError("OIDC endpoint path is invalid")
    for raw_segment in path.split("/")[1:]:
        segment = unquote(raw_segment)
        if not segment or segment in {".", ".."} or "/" in segment or "\\" in segment:
            raise AuthenticationRequiredError("OIDC endpoint path is invalid")
    return path.rstrip("/")


def _parse_endpoint(url: str, *, label: str) -> tuple[Any, str]:
    parsed = urlparse(url)
    try:
        _ = parsed.port
    except ValueError as exc:
        raise AuthenticationRequiredError(f"OIDC {label} configuration is invalid") from exc
    if (
        not parsed.scheme
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.params
        or parsed.query
        or parsed.fragment
    ):
        raise AuthenticationRequiredError(f"OIDC {label} configuration is invalid")
    return parsed, _validate_path(parsed.path)


def _origin(parsed: Any) -> tuple[str, str, int | None]:
    return parsed.scheme.lower(), parsed.hostname.lower(), parsed.port


def _origin_url(parsed: Any) -> str:
    host = f"[{parsed.hostname}]" if ":" in parsed.hostname else parsed.hostname
    port = f":{parsed.port}" if parsed.port is not None else ""
    return f"{parsed.scheme.lower()}://{host.lower()}{port}"


def _trusted_endpoint(url: str, settings: Settings) -> str:
    parsed, _ = _parse_endpoint(url, label="endpoint")
    loopback = parsed.hostname in {"127.0.0.1", "localhost", "::1"}
    if parsed.scheme == "https" and parsed.hostname:
        return url
    if settings.environment != "production" and parsed.scheme == "http" and loopback:
        return url
    raise AuthenticationRequiredError("OIDC endpoint configuration is invalid")


def _validated_issuer(settings: Settings) -> tuple[str, Any, str]:
    issuer = _trusted_endpoint(str(settings.oidc_issuer).rstrip("/"), settings)
    parsed, path = _parse_endpoint(issuer, label="issuer")
    return issuer, parsed, path


def _internal_origin(settings: Settings, issuer_path: str) -> str | None:
    if not settings.oidc_internal_base_url:
        return None
    base, base_path = _parse_endpoint(
        settings.oidc_internal_base_url.rstrip("/"), label="internal endpoint"
    )
    if (
        settings.environment == "production"
        or base.scheme != "http"
        or base_path != issuer_path
    ):
        raise AuthenticationRequiredError("OIDC internal endpoint configuration is invalid")
    return _origin_url(base)


def _internal_endpoint(public_url: str, settings: Settings) -> str:
    """Replace only the validated public origin, preserving the complete trusted path."""
    issuer, issuer_parsed, issuer_path = _validated_issuer(settings)
    endpoint, endpoint_path = _parse_endpoint(public_url, label="endpoint")
    if (
        _origin(endpoint) != _origin(issuer_parsed)
        or not endpoint_path.startswith(f"{issuer_path}/")
    ):
        raise AuthenticationRequiredError("OIDC endpoint origin or path is not trusted")
    internal_origin = _internal_origin(settings, issuer_path)
    if internal_origin is None:
        return _trusted_endpoint(public_url, settings)
    return f"{internal_origin}{endpoint_path}"


class KeycloakOIDCAuthenticationAdapter:
    """Validate Keycloak access tokens and resolve their provisioned local user."""

    def __init__(
        self,
        settings: Settings,
        *,
        discovery_transport: httpx.AsyncBaseTransport | None = None,
        signing_key_resolver: SigningKeyResolver | None = None,
        user_resolver: UserResolver | None = None,
    ) -> None:
        if (
            not settings.oidc_enabled
            or not settings.oidc_issuer
            or not settings.oidc_client_id
            or not settings.oidc_audience
        ):
            raise AuthenticationRequiredError("OIDC application authentication is not configured")
        self._settings = settings
        self._issuer, _, self._issuer_path = _validated_issuer(settings)
        self._internal_origin = _internal_origin(settings, self._issuer_path)
        self._discovery_transport = discovery_transport
        self._signing_key_resolver = signing_key_resolver
        self._user_resolver = user_resolver or self._resolve_user
        self._jwk_client: PyJWKClient | None = None
        self._jwk_lock = asyncio.Lock()

    async def _resolve_user(self, external_subject: str) -> UUID | None:
        async with SessionFactory() as session:
            return await session.scalar(
                text("SELECT resolve_authenticated_user(:subject)"),
                {"subject": external_subject},
            )

    async def _get_jwk_client(self) -> PyJWKClient:
        if self._jwk_client is not None:
            return self._jwk_client
        async with self._jwk_lock:
            if self._jwk_client is not None:
                return self._jwk_client
            discovery_url = _internal_endpoint(
                f"{self._issuer}/.well-known/openid-configuration", self._settings
            )
            async with httpx.AsyncClient(
                timeout=self._settings.oidc_request_timeout_seconds,
                follow_redirects=False,
                transport=self._discovery_transport,
            ) as client:
                response = await client.get(discovery_url)
                response.raise_for_status()
                metadata = response.json()
            if metadata.get("issuer") != self._issuer:
                raise AuthenticationRequiredError("OIDC discovery issuer mismatch")
            jwks_uri = _internal_endpoint(
                str(metadata.get("jwks_uri", "")), self._settings
            )
            self._jwk_client = PyJWKClient(
                jwks_uri,
                cache_keys=True,
                cache_jwk_set=True,
                lifespan=300,
                timeout=self._settings.oidc_request_timeout_seconds,
            )
            return self._jwk_client

    async def _signing_key(self, credential: str) -> Any:
        if self._signing_key_resolver is not None:
            return await asyncio.to_thread(self._signing_key_resolver, credential)
        client = await self._get_jwk_client()
        return (await asyncio.to_thread(client.get_signing_key_from_jwt, credential)).key

    async def authenticate(self, credential: str) -> AuthenticatedIdentity:
        try:
            header = jwt.get_unverified_header(credential)
            if header.get("alg") != "RS256" or not isinstance(header.get("kid"), str):
                raise AuthenticationRequiredError("Bearer token algorithm is not allowed")
            key = await self._signing_key(credential)
            claims = jwt.decode(
                credential,
                key,
                algorithms=["RS256"],
                audience=self._settings.oidc_audience,
                issuer=self._issuer,
                leeway=self._settings.oidc_clock_skew_seconds,
                options={"require": ["iss", "sub", "aud", "exp", "iat", "azp"]},
            )
            subject = claims.get("sub")
            if (
                not isinstance(subject, str)
                or not subject
                or claims.get("azp") != self._settings.oidc_client_id
            ):
                raise AuthenticationRequiredError("Bearer token required claims are invalid")
            external_subject = issuer_qualified_subject(self._issuer, subject)
            user_id = await self._user_resolver(external_subject)
            if user_id is None:
                raise AuthenticationRequiredError("Bearer identity has not been provisioned")
            return AuthenticatedIdentity(subject=external_subject, user_id=user_id)
        except AuthenticationRequiredError:
            raise
        except (jwt.PyJWTError, httpx.HTTPError, ValueError, TypeError) as exc:
            raise AuthenticationRequiredError("Bearer token validation failed") from exc
