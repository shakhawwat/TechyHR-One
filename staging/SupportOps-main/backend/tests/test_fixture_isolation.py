from uuid import uuid4

from app.main import app
from app.models.user import UserRole
from tests.conftest import SyncASGIClient, create_test_user_direct


PASSWORD = "StrongPassword123!"


def _create_authenticated_sync_client() -> SyncASGIClient:
    client = SyncASGIClient()
    email = f"fixture-admin-{uuid4()}@example.com"

    user = client.portal.call(
        create_test_user_direct,
        email=email,
        password=PASSWORD,
        full_name="Fixture Isolation Administrator",
        role=UserRole.ADMINISTRATOR,
    )
    assert user.role == UserRole.ADMINISTRATOR

    login_response = client.post(
        "/auth/login",
        data={
            "username": email,
            "password": PASSWORD,
        },
    )
    assert login_response.status_code == 200

    token = login_response.json()["access_token"]
    client.headers.update(
        {"Authorization": f"Bearer {token}"}
    )
    return client


def test_sync_client_does_not_leak_authorization_between_instances() -> None:
    authenticated_client = _create_authenticated_sync_client()
    try:
        assert "Authorization" in authenticated_client.headers
    finally:
        authenticated_client.close()

    anonymous_client = SyncASGIClient()
    try:
        response = anonymous_client.get("/auth/me")
        assert "Authorization" not in anonymous_client.headers
        assert response.status_code == 401
    finally:
        anonymous_client.close()


def test_sync_client_clears_dependency_overrides_on_close() -> None:
    client = SyncASGIClient()
    app.dependency_overrides[object()] = lambda: None

    client.close()

    assert app.dependency_overrides == {}


def test_sync_client_portal_call_supports_sync_and_async() -> None:
    client = SyncASGIClient()

    async def async_value() -> str:
        return "async-ok"

    try:
        assert client.portal.call(lambda: "sync-ok") == "sync-ok"
        assert client.portal.call(async_value) == "async-ok"
    finally:
        client.close()


def test_sync_client_lifespan_setup_and_teardown_are_repeatable() -> None:
    first = SyncASGIClient()
    try:
        first_response = first.get("/health/live")
        assert first_response.status_code == 200
    finally:
        first.close()

    second = SyncASGIClient()
    try:
        second_response = second.get("/health/live")
        assert second_response.status_code == 200
    finally:
        second.close()
