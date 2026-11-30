from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
import pytest
import httpx
from cryptography.hazmat.primitives.asymmetric import rsa

from app.auth.keycloak import KeycloakOIDCAuthenticationAdapter
from app.core.config import Settings
from app.core.security import AuthenticationRequiredError


ISSUER = "https://identity.example/realms/techyhr-dev"
AUDIENCE = "techyhr-api"
CLIENT_ID = "techyhr-local-admin"
USER_ID = UUID("1f4786a1-80b1-4941-8efe-f481c802f0d3")
PRIVATE_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_PRIVATE_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def settings() -> Settings:
    return Settings(
        environment="test",
        oidc_enabled=True,
        oidc_issuer=ISSUER,
        oidc_client_id=CLIENT_ID,
        oidc_audience=AUDIENCE,
        oidc_clock_skew_seconds=0,
    )


def docker_settings(**changes: object) -> Settings:
    values: dict[str, object] = {
        "environment": "test",
        "oidc_enabled": True,
        "oidc_issuer": "http://127.0.0.1:8180/realms/techyhr-dev",
        "oidc_internal_base_url": "http://keycloak:8080/realms/techyhr-dev",
        "oidc_client_id": CLIENT_ID,
        "oidc_audience": AUDIENCE,
    }
    values.update(changes)
    return Settings(**values)


def token(**changes: object) -> str:
    now = datetime.now(UTC)
    claims: dict[str, object] = {
        "iss": ISSUER,
        "sub": "provider-subject",
        "aud": AUDIENCE,
        "azp": CLIENT_ID,
        "iat": now,
        "exp": now + timedelta(minutes=5),
    }
    claims.update(changes)
    return jwt.encode(claims, PRIVATE_KEY, algorithm="RS256", headers={"kid": "test-key"})


def adapter(*, resolver_result: UUID | None = USER_ID) -> KeycloakOIDCAuthenticationAdapter:
    async def resolve(external_subject: str) -> UUID | None:
        assert external_subject == f"oidc|{ISSUER}|provider-subject"
        return resolver_result

    return KeycloakOIDCAuthenticationAdapter(
        settings(),
        signing_key_resolver=lambda credential: PRIVATE_KEY.public_key(),
        user_resolver=resolve,
    )


@pytest.mark.asyncio
async def test_keycloak_token_validates_and_resolves_provisioned_user() -> None:
    identity = await adapter().authenticate(token())
    assert identity.user_id == USER_ID
    assert identity.subject == f"oidc|{ISSUER}|provider-subject"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "claims",
    [
        {"iss": "https://attacker.example"},
        {"aud": "other-api"},
        {"exp": datetime.now(UTC) - timedelta(minutes=1)},
        {"azp": "other-client"},
        {"sub": ""},
    ],
)
async def test_keycloak_rejects_invalid_required_claims(claims: dict[str, object]) -> None:
    with pytest.raises(AuthenticationRequiredError):
        await adapter().authenticate(token(**claims))


@pytest.mark.asyncio
async def test_keycloak_rejects_invalid_signature() -> None:
    now = datetime.now(UTC)
    forged = jwt.encode(
        {
            "iss": ISSUER, "sub": "provider-subject", "aud": AUDIENCE,
            "azp": CLIENT_ID, "iat": now, "exp": now + timedelta(minutes=5),
        },
        OTHER_PRIVATE_KEY,
        algorithm="RS256",
        headers={"kid": "test-key"},
    )
    with pytest.raises(AuthenticationRequiredError):
        await adapter().authenticate(forged)


@pytest.mark.asyncio
async def test_keycloak_rejects_unprovisioned_subject() -> None:
    with pytest.raises(AuthenticationRequiredError):
        await adapter(resolver_result=None).authenticate(token())


@pytest.mark.asyncio
async def test_keycloak_rejects_token_without_required_claim() -> None:
    now = datetime.now(UTC)
    missing_audience = jwt.encode(
        {"iss": ISSUER, "sub": "provider-subject", "azp": CLIENT_ID,
         "iat": now, "exp": now + timedelta(minutes=5)},
        PRIVATE_KEY,
        algorithm="RS256",
        headers={"kid": "test-key"},
    )
    with pytest.raises(AuthenticationRequiredError):
        await adapter().authenticate(missing_audience)


@pytest.mark.asyncio
async def test_internal_discovery_and_jwks_replace_only_public_origin() -> None:
    requests: list[str] = []

    def discovery(request: httpx.Request) -> httpx.Response:
        requests.append(str(request.url))
        return httpx.Response(
            200,
            json={
                "issuer": "http://127.0.0.1:8180/realms/techyhr-dev",
                "jwks_uri": (
                    "http://127.0.0.1:8180/realms/techyhr-dev/"
                    "protocol/openid-connect/certs"
                ),
            },
        )

    configured = KeycloakOIDCAuthenticationAdapter(
        docker_settings(), discovery_transport=httpx.MockTransport(discovery)
    )
    client = await configured._get_jwk_client()

    assert requests == [
        "http://keycloak:8080/realms/techyhr-dev/.well-known/openid-configuration"
    ]
    assert client.uri == (
        "http://keycloak:8080/realms/techyhr-dev/protocol/openid-connect/certs"
    )
    assert "/realms/techyhr-dev/realms/techyhr-dev/" not in client.uri


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "jwks_uri",
    [
        "http://attacker.example/realms/techyhr-dev/protocol/openid-connect/certs",
        "http://127.0.0.1:8181/realms/techyhr-dev/protocol/openid-connect/certs",
        "http://127.0.0.1:8180/realms/other/protocol/openid-connect/certs",
        "http://127.0.0.1:8180/realms/techyhr-dev/../other/certs",
        "http://127.0.0.1:8180/realms/techyhr-dev/protocol%2Fopenid-connect/certs",
        "http://127.0.0.1:8180/realms/techyhr-dev/certs?source=other",
        "http://user:password@127.0.0.1:8180/realms/techyhr-dev/certs",
    ],
)
async def test_internal_jwks_rejects_untrusted_or_malformed_url(jwks_uri: str) -> None:
    def discovery(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "issuer": "http://127.0.0.1:8180/realms/techyhr-dev",
                "jwks_uri": jwks_uri,
            },
        )

    configured = KeycloakOIDCAuthenticationAdapter(
        docker_settings(), discovery_transport=httpx.MockTransport(discovery)
    )
    with pytest.raises(AuthenticationRequiredError):
        await configured._get_jwk_client()


@pytest.mark.parametrize(
    "changes",
    [
        {"oidc_issuer": "http://user:password@127.0.0.1:8180/realms/techyhr-dev"},
        {"oidc_issuer": "http://127.0.0.1:8180/realms/../master"},
        {"oidc_issuer": "http://127.0.0.1:bad/realms/techyhr-dev"},
        {"oidc_internal_base_url": "http://keycloak:8080/realms/other"},
        {"oidc_internal_base_url": "http://keycloak:8080/realms/techyhr-dev?unsafe=1"},
        {"oidc_internal_base_url": "http://user:password@keycloak:8080/realms/techyhr-dev"},
        {"oidc_internal_base_url": "https://keycloak:8443/realms/techyhr-dev"},
    ],
)
def test_keycloak_rejects_malformed_public_or_internal_configuration(
    changes: dict[str, object],
) -> None:
    with pytest.raises(AuthenticationRequiredError):
        KeycloakOIDCAuthenticationAdapter(docker_settings(**changes))
