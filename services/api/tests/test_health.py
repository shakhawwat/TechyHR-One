import pytest
from httpx import AsyncClient

from app.core.security import AuthenticationRequiredError, UnconfiguredAuthenticationAdapter


@pytest.mark.asyncio
async def test_health(client: AsyncClient) -> None:
    response = await client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.asyncio
async def test_ready(client: AsyncClient) -> None:
    response = await client.get("/api/v1/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready"}


@pytest.mark.asyncio
async def test_untrusted_tenant_header_has_no_effect(client: AsyncClient) -> None:
    baseline = await client.get("/api/v1/health")
    with_untrusted_header = await client.get(
        "/api/v1/health", headers={"X-Tenant-ID": "00000000-0000-0000-0000-000000000001"}
    )
    assert with_untrusted_header.status_code == baseline.status_code == 200
    assert with_untrusted_header.json() == baseline.json() == {"status": "ok"}


@pytest.mark.asyncio
async def test_production_authentication_adapter_is_fail_closed() -> None:
    with pytest.raises(AuthenticationRequiredError):
        await UnconfiguredAuthenticationAdapter().authenticate("untrusted-credential")
