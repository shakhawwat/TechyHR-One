import pytest
from uuid import UUID
from httpx import AsyncClient

from app.api.dependencies import get_authentication_adapter
from app.core.security import AuthenticatedIdentity
from app.main import app

TEST_TENANT = UUID("33f45006-6d99-4934-a88c-3f8c11d8a27d")
TEST_ADMIN = UUID("1f4786a1-80b1-4941-8efe-f481c802f0d3")


class FakeAuthAdapter:
    def __init__(self, user_id: UUID) -> None:
        self.identity = AuthenticatedIdentity(str(user_id), user_id)

    async def authenticate(self, credential: str) -> AuthenticatedIdentity:
        return self.identity


@pytest.fixture(autouse=True)
def override_auth():
    app.dependency_overrides[get_authentication_adapter] = lambda: FakeAuthAdapter(TEST_ADMIN)
    yield
    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_voice_dashboard_endpoint(client: AsyncClient):
    headers = {
        "Authorization": "Bearer fake-token",
        "X-Tenant-ID": str(TEST_TENANT),
    }
    response = await client.get(f"/api/v1/tenants/{TEST_TENANT}/voice/dashboard", headers=headers)
    assert response.status_code == 200, response.text
    data = response.json()
    assert "total_calls" in data
    assert "active_calls" in data
    assert "ai_answered_calls" in data
    assert "gateway_health" in data
    assert data["gateway_health"]["business_number"] == "09658634099"
    assert "traffic_series" in data
    assert "distribution" in data


@pytest.mark.asyncio
async def test_voice_live_calls_endpoint(client: AsyncClient):
    headers = {
        "Authorization": "Bearer fake-token",
        "X-Tenant-ID": str(TEST_TENANT),
    }
    response = await client.get(f"/api/v1/tenants/{TEST_TENANT}/voice/live-calls", headers=headers)
    assert response.status_code == 200, response.text
    data = response.json()
    assert isinstance(data, list)


@pytest.mark.asyncio
async def test_voice_agent_settings_get_and_update(client: AsyncClient):
    headers = {
        "Authorization": "Bearer fake-token",
        "X-Tenant-ID": str(TEST_TENANT),
    }
    get_res = await client.get(f"/api/v1/tenants/{TEST_TENANT}/voice/agents/settings", headers=headers)
    assert get_res.status_code == 200, get_res.text
    current = get_res.json()
    assert "agent_name" in current
    version = current["version"]

    update_payload = {
        "expected_version": version,
        "agent_name": "TechyHR AI Concierge",
        "greeting_en": "Hello! Welcome to Techy Fellow Limited. How can I assist you?",
        "greeting_bn": "হ্যালো! টেকি ফেলো লিমিটেডে স্বাগতম। আমি আপনাকে কীভাবে সাহায্য করতে পারি?",
        "preferred_language": "en",
        "stt_model": "small",
        "llm_model": "openai/gpt-oss-20b",
        "tts_voice_en": "en_US-hifi_tts_92-medium",
        "tts_voice_bn": "bn_BD-google-medium",
        "max_output_tokens": 128,
        "silence_timeout_seconds": 8,
        "max_call_duration_seconds": 600,
        "escalation_behavior": "transfer_human",
    }
    put_res = await client.put(f"/api/v1/tenants/{TEST_TENANT}/voice/agents/settings", json=update_payload, headers=headers)
    assert put_res.status_code == 200, put_res.text
    updated = put_res.json()
    assert updated["agent_name"] == "TechyHR AI Concierge"
    assert updated["version"] == version + 1


@pytest.mark.asyncio
async def test_voice_ivr_settings(client: AsyncClient):
    headers = {
        "Authorization": "Bearer fake-token",
        "X-Tenant-ID": str(TEST_TENANT),
    }
    res = await client.get(f"/api/v1/tenants/{TEST_TENANT}/voice/ivr/settings", headers=headers)
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["business_number"] == "09658634099"
    assert "extensions" in data
    assert len(data["extensions"]) > 0


@pytest.mark.asyncio
async def test_voice_handover_queue(client: AsyncClient):
    headers = {
        "Authorization": "Bearer fake-token",
        "X-Tenant-ID": str(TEST_TENANT),
    }
    res = await client.get(f"/api/v1/tenants/{TEST_TENANT}/voice/handover/queue", headers=headers)
    assert res.status_code == 200, res.text
    data = res.json()
    assert "pending_transfers" in data
    assert "agents" in data
    assert "transfer_stats" in data


@pytest.mark.asyncio
async def test_voice_call_history(client: AsyncClient):
    headers = {
        "Authorization": "Bearer fake-token",
        "X-Tenant-ID": str(TEST_TENANT),
    }
    res = await client.get(f"/api/v1/tenants/{TEST_TENANT}/voice/call-history", headers=headers)
    assert res.status_code == 200, res.text
    data = res.json()
    assert isinstance(data, list)


@pytest.mark.asyncio
async def test_voice_analytics(client: AsyncClient):
    headers = {
        "Authorization": "Bearer fake-token",
        "X-Tenant-ID": str(TEST_TENANT),
    }
    res = await client.get(f"/api/v1/tenants/{TEST_TENANT}/voice/analytics?days=7", headers=headers)
    assert res.status_code == 200, res.text
    data = res.json()
    assert "daily_volume" in data
    assert "ai_resolution_rate" in data
    assert "stt_latency_ms" in data
    assert "groq_latency_ms" in data
    assert "tts_latency_ms" in data
