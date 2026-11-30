from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import secrets
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlencode, urlparse
import webbrowser
from collections.abc import Callable

import httpx

from app.auth.oidc import OIDCConfigurationError, OIDCIdentityVerificationError
from app.core.config import Settings


class _CallbackHandler(BaseHTTPRequestHandler):
    expected_state = ""
    result: dict[str, str] = {}

    def do_GET(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
        query = parse_qs(urlparse(self.path).query)
        state = query.get("state", [""])[0]
        code = query.get("code", [""])[0]
        error = query.get("error", [""])[0]
        if state != self.expected_state:
            type(self).result = {"error": "OIDC callback state mismatch"}
            status = 400
        elif error or not code:
            type(self).result = {"error": "OIDC provider did not authorize the login"}
            status = 400
        else:
            type(self).result = {"code": code}
            status = 200
        body = b"Authentication received. Return to the terminal."
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        return


async def browser_authorization_code(
    settings: Settings,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
    browser_open: Callable[[str], bool] = webbrowser.open,
) -> str:
    """Run a loopback Authorization Code + PKCE login and return the token in memory."""
    if not settings.oidc_enabled or not settings.oidc_issuer or not settings.oidc_client_id:
        raise OIDCConfigurationError("OIDC browser authentication is not configured")
    redirect = urlparse(settings.oidc_redirect_uri)
    if redirect.scheme != "http" or redirect.hostname not in {"127.0.0.1", "localhost"}:
        raise OIDCConfigurationError("OIDC redirect must use a loopback HTTP address")
    if redirect.port is None or redirect.path != "/callback":
        raise OIDCConfigurationError("OIDC redirect must include a port and /callback path")

    issuer = settings.oidc_issuer.rstrip("/")
    async with httpx.AsyncClient(
        timeout=settings.oidc_request_timeout_seconds,
        follow_redirects=False,
        transport=transport,
    ) as client:
        discovery = await client.get(f"{issuer}/.well-known/openid-configuration")
        discovery.raise_for_status()
        metadata = discovery.json()
        if metadata.get("issuer") != issuer:
            raise OIDCIdentityVerificationError("OIDC discovery issuer mismatch")
        authorization_endpoint = str(metadata.get("authorization_endpoint", ""))
        token_endpoint = str(metadata.get("token_endpoint", ""))
        if not authorization_endpoint or not token_endpoint:
            raise OIDCConfigurationError("OIDC provider lacks browser login endpoints")

        state = secrets.token_urlsafe(32)
        verifier = secrets.token_urlsafe(64)
        challenge = base64.urlsafe_b64encode(
            hashlib.sha256(verifier.encode()).digest()
        ).rstrip(b"=").decode()
        handler = type("OIDCCallbackHandler", (_CallbackHandler,), {})
        handler.expected_state = state
        handler.result = {}
        server = HTTPServer((redirect.hostname, redirect.port), handler)
        server.timeout = settings.oidc_browser_timeout_seconds
        try:
            authorization_url = authorization_endpoint + "?" + urlencode({
                "response_type": "code",
                "client_id": settings.oidc_client_id,
                "redirect_uri": settings.oidc_redirect_uri,
                "scope": "openid profile email",
                "state": state,
                "code_challenge": challenge,
                "code_challenge_method": "S256",
            })
            if not browser_open(authorization_url):
                raise OIDCIdentityVerificationError("Could not open the local browser")
            await asyncio.to_thread(server.handle_request)
        finally:
            server.server_close()
        if "code" not in handler.result:
            raise OIDCIdentityVerificationError(
                handler.result.get("error", "OIDC browser login timed out")
            )
        token_response = await client.post(token_endpoint, data={
            "grant_type": "authorization_code",
            "client_id": settings.oidc_client_id,
            "redirect_uri": settings.oidc_redirect_uri,
            "code": handler.result["code"],
            "code_verifier": verifier,
        })
        if token_response.status_code != 200:
            raise OIDCIdentityVerificationError("OIDC authorization code exchange failed")
        try:
            access_token = token_response.json()["access_token"]
        except (json.JSONDecodeError, KeyError, TypeError) as exc:
            raise OIDCIdentityVerificationError("OIDC token response is invalid") from exc
        if not isinstance(access_token, str) or not access_token:
            raise OIDCIdentityVerificationError("OIDC token response is invalid")
        return access_token
