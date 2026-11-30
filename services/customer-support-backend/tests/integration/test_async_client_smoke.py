import pytest


@pytest.mark.asyncio
async def test_async_asgi_client_health(
    async_anonymous_client,
) -> None:
    live = await async_anonymous_client.get("/health/live")
    assert live.status_code == 200
    assert live.json()["status"] == "ok"

    ready = await async_anonymous_client.get("/health/ready")
    assert ready.status_code in {200, 503}
    assert ready.json()["status"] in {"ready", "not_ready"}
