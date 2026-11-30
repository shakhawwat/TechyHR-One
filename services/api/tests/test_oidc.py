import httpx
import pytest
from collections.abc import Callable
import socket
from threading import Thread
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlencode, urlparse
from urllib.request import urlopen

from app.auth.oidc import (
    OIDCConfigurationError,
    OIDCIdentityVerificationError,
    OIDCUserInfoVerifier,
)
from app.auth.pkce import browser_authorization_code
from app.core.config import Settings


def configured_settings(**changes: object) -> Settings:
    values: dict[str, object] = {
        "environment": "test",
        "oidc_enabled": True,
        "oidc_issuer": "https://identity.example/realm/development",
    }
    values.update(changes)
    return Settings(**values)


@pytest.mark.asyncio
async def test_oidc_verifies_subject_using_discovery_and_userinfo() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/.well-known/openid-configuration"):
            return httpx.Response(200, json={
                "issuer": "https://identity.example/realm/development",
                "userinfo_endpoint": "https://identity.example/realm/development/userinfo",
            })
        assert request.headers["Authorization"] == "Bearer private-access-token"
        return httpx.Response(200, json={"sub": "genuine-provider-subject"})

    identity = await OIDCUserInfoVerifier(
        configured_settings(), transport=httpx.MockTransport(handler)
    ).verify_access_token("private-access-token")
    assert identity.subject == "genuine-provider-subject"
    assert identity.external_subject == (
        "oidc|https://identity.example/realm/development|genuine-provider-subject"
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [401, 403, 500])
async def test_oidc_rejects_tokens_not_accepted_by_provider(status: int) -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/.well-known/openid-configuration"):
            return httpx.Response(200, json={
                "issuer": "https://identity.example/realm/development",
                "userinfo_endpoint": "https://identity.example/userinfo",
            })
        return httpx.Response(status)

    with pytest.raises(OIDCIdentityVerificationError):
        await OIDCUserInfoVerifier(
            configured_settings(), transport=httpx.MockTransport(handler)
        ).verify_access_token("rejected-token")


@pytest.mark.asyncio
async def test_oidc_rejects_discovery_issuer_substitution() -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json={
        "issuer": "https://attacker.example",
        "userinfo_endpoint": "https://attacker.example/userinfo",
    }))
    with pytest.raises(OIDCIdentityVerificationError):
        await OIDCUserInfoVerifier(configured_settings(), transport=transport).verify_access_token(
            "token"
        )


def test_oidc_is_fail_closed_when_disabled() -> None:
    with pytest.raises(OIDCConfigurationError):
        OIDCUserInfoVerifier(configured_settings(oidc_enabled=False))


def test_oidc_rejects_insecure_nonlocal_provider() -> None:
    with pytest.raises(OIDCConfigurationError):
        OIDCUserInfoVerifier(configured_settings(oidc_issuer="http://identity.example"))


@pytest.mark.asyncio
async def test_pkce_browser_login_is_fail_closed_when_disabled() -> None:
    with pytest.raises(OIDCConfigurationError):
        await browser_authorization_code(configured_settings(oidc_enabled=False))


@pytest.mark.asyncio
async def test_pkce_browser_login_requires_loopback_callback() -> None:
    with pytest.raises(OIDCConfigurationError):
        await browser_authorization_code(configured_settings(
            oidc_client_id="techyhr-local-admin",
            oidc_redirect_uri="https://public.example/callback",
        ))


def _unused_loopback_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def _pkce_transport() -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/.well-known/openid-configuration"):
            return httpx.Response(200, json={
                "issuer": "https://identity.example/realm/development",
                "authorization_endpoint": "https://identity.example/authorize",
                "token_endpoint": "https://identity.example/token",
            })
        assert request.url.path == "/token"
        assert request.headers["content-type"].startswith(
            "application/x-www-form-urlencoded"
        )
        body = parse_qs(request.content.decode())
        assert body["grant_type"] == ["authorization_code"]
        assert body["code"] == ["provider-authorization-code"]
        assert body["code_verifier"][0]
        return httpx.Response(200, json={"access_token": "private-access-token"})

    return httpx.MockTransport(handler)


def _callback_browser(
    transform: Callable[[dict[str, list[str]]], dict[str, str]],
) -> tuple[Callable[[str], bool], list[Thread]]:
    threads: list[Thread] = []

    def open_browser(authorization_url: str) -> bool:
        authorization = parse_qs(urlparse(authorization_url).query)
        callback_parameters = transform(authorization)
        callback_url = authorization["redirect_uri"][0] + "?" + urlencode(
            callback_parameters
        )

        def request_callback() -> None:
            try:
                with urlopen(callback_url, timeout=2) as response:
                    response.read()
            except HTTPError as exc:
                exc.read()

        thread = Thread(target=request_callback, daemon=True)
        threads.append(thread)
        thread.start()
        return True

    return open_browser, threads


def _pkce_settings(port: int, **changes: object) -> Settings:
    values: dict[str, object] = {
        "oidc_client_id": "techyhr-local-admin",
        "oidc_redirect_uri": f"http://127.0.0.1:{port}/callback",
        "oidc_browser_timeout_seconds": 1,
    }
    values.update(changes)
    return configured_settings(**values)


@pytest.mark.asyncio
async def test_pkce_successful_callback_exchanges_code_without_exposing_it() -> None:
    browser, threads = _callback_browser(lambda authorization: {
        "state": authorization["state"][0],
        "code": "provider-authorization-code",
    })
    token = await browser_authorization_code(
        _pkce_settings(_unused_loopback_port()),
        transport=_pkce_transport(),
        browser_open=browser,
    )
    for thread in threads:
        thread.join(timeout=2)
    assert token == "private-access-token"


@pytest.mark.asyncio
async def test_pkce_rejects_callback_with_invalid_state() -> None:
    browser, threads = _callback_browser(lambda authorization: {
        "state": "attacker-state",
        "code": "provider-authorization-code",
    })
    with pytest.raises(OIDCIdentityVerificationError, match="state mismatch"):
        await browser_authorization_code(
            _pkce_settings(_unused_loopback_port()),
            transport=_pkce_transport(),
            browser_open=browser,
        )
    for thread in threads:
        thread.join(timeout=2)


@pytest.mark.asyncio
async def test_pkce_reports_authorization_callback_error() -> None:
    browser, threads = _callback_browser(lambda authorization: {
        "state": authorization["state"][0],
        "error": "access_denied",
    })
    with pytest.raises(OIDCIdentityVerificationError, match="did not authorize"):
        await browser_authorization_code(
            _pkce_settings(_unused_loopback_port()),
            transport=_pkce_transport(),
            browser_open=browser,
        )
    for thread in threads:
        thread.join(timeout=2)


@pytest.mark.asyncio
async def test_pkce_reports_real_callback_timeout() -> None:
    with pytest.raises(OIDCIdentityVerificationError, match="timed out"):
        await browser_authorization_code(
            _pkce_settings(
                _unused_loopback_port(), oidc_browser_timeout_seconds=0.01
            ),
            transport=_pkce_transport(),
            browser_open=lambda authorization_url: True,
        )
