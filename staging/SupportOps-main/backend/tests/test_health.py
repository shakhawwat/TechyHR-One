from fastapi.testclient import TestClient

from app.core.config import settings


def test_liveness_check(
    client: TestClient,
) -> None:
    response = client.get("/health/live")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "supportops-ai-backend",
        "environment": settings.environment,
    }
