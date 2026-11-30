from uuid import uuid4

from httpx import Response
from fastapi.testclient import TestClient

from tests.conftest import SyncASGIClient


PASSWORD = "StrongPassword123!"


def _create_user(
    client: TestClient,
    *,
    role: str = "customer",
    email: str | None = None,
) -> dict[str, object]:
    response = client.post(
        "/users",
        json={
            "email": email or f"user-{role}-{uuid4()}@example.com",
            "password": PASSWORD,
            "full_name": f"{role.title()} Test User",
            "role": role,
        },
    )
    assert response.status_code == 201
    return response.json()


def _login(
    client: TestClient,
    *,
    email: str,
    password: str = PASSWORD,
) -> str:
    response = client.post(
        "/auth/login",
        data={
            "username": email,
            "password": password,
        },
    )
    assert response.status_code == 200
    return response.json()["access_token"]


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _create_user_as(
    client: TestClient,
    *,
    token: str,
    role: str,
) -> Response:
    return client.post(
        "/users",
        headers=_headers(token),
        json={
            "email": f"attempt-{role}-{uuid4()}@example.com",
            "password": PASSWORD,
            "full_name": f"Attempt {role}",
            "role": role,
        },
    )


def test_anonymous_cannot_create_any_user_role(
    anonymous_client: TestClient,
) -> None:
    for role in [
        "customer",
        "support_agent",
        "supervisor",
        "administrator",
    ]:
        response = anonymous_client.post(
            "/users",
            json={
                "email": f"anonymous-{role}-{uuid4()}@example.com",
                "password": PASSWORD,
                "full_name": "Anonymous Attempt",
                "role": role,
            },
        )

        assert response.status_code == 401


def test_customer_cannot_create_privileged_users(
    client: TestClient,
) -> None:
    customer = _create_user(client, role="customer")
    token = _login(client, email=str(customer["email"]))

    for role in ["support_agent", "supervisor", "administrator"]:
        response = _create_user_as(client, token=token, role=role)
        assert response.status_code == 403


def test_support_agent_cannot_create_privileged_users(
    client: TestClient,
) -> None:
    agent = _create_user(client, role="support_agent")
    token = _login(client, email=str(agent["email"]))

    for role in ["support_agent", "supervisor", "administrator"]:
        response = _create_user_as(client, token=token, role=role)
        assert response.status_code == 403


def test_supervisor_can_create_support_agent_but_not_supervisor_or_admin(
    client: TestClient,
) -> None:
    supervisor = _create_user(client, role="supervisor")
    token = _login(client, email=str(supervisor["email"]))

    support_agent = _create_user_as(
        client,
        token=token,
        role="support_agent",
    )
    assert support_agent.status_code == 201
    assert support_agent.json()["role"] == "support_agent"

    for role in ["supervisor", "administrator"]:
        response = _create_user_as(client, token=token, role=role)
        assert response.status_code == 403


def test_administrator_can_create_all_roles_and_reject_duplicate_email(
    client: TestClient,
) -> None:
    for role in [
        "customer",
        "support_agent",
        "supervisor",
        "administrator",
    ]:
        created = _create_user(client, role=role)
        assert created["role"] == role

    duplicate_email = f"duplicate-{uuid4()}@example.com"
    first = _create_user(client, email=duplicate_email)
    assert first["email"] == duplicate_email

    response = client.post(
        "/users",
        json={
            "email": duplicate_email,
            "password": PASSWORD,
            "full_name": "Duplicate User",
            "role": "customer",
        },
    )

    assert response.status_code == 409
    assert response.json() == {
        "detail": "A user with this email already exists.",
    }


def test_generic_user_detail_is_admin_only(
    client: TestClient,
) -> None:
    created = _create_user(client, role="customer")
    user_id = created["id"]

    anonymous_client = SyncASGIClient()
    try:
        assert anonymous_client.get(f"/users/{user_id}").status_code == 401
    finally:
        anonymous_client.close()

    for role in ["customer", "support_agent", "supervisor"]:
        actor = _create_user(client, role=role)
        token = _login(client, email=str(actor["email"]))
        response = client.get(f"/users/{user_id}", headers=_headers(token))
        assert response.status_code == 403

    admin_response = client.get(f"/users/{user_id}")
    assert admin_response.status_code == 200
    assert admin_response.json()["id"] == user_id


def test_get_missing_user_returns_404_for_admin(
    client: TestClient,
) -> None:
    response = client.get(
        f"/users/{uuid4()}",
    )

    assert response.status_code == 404
    assert response.json() == {
        "detail": "User not found.",
    }


def test_invalid_user_id_returns_422_for_admin(
    client: TestClient,
) -> None:
    response = client.get(
        "/users/not-a-valid-uuid",
    )

    assert response.status_code == 422


def test_non_admin_cannot_change_roles_or_deactivate_users(
    client: TestClient,
) -> None:
    target = _create_user(client, role="support_agent")

    for role in ["customer", "support_agent", "supervisor"]:
        actor = _create_user(client, role=role)
        token = _login(client, email=str(actor["email"]))
        response = client.patch(
            f"/users/{target['id']}",
            headers=_headers(token),
            json={
                "role": "administrator",
                "is_active": False,
            },
        )
        assert response.status_code == 403


def test_inactive_account_cannot_login_and_existing_token_is_rejected(
    client: TestClient,
) -> None:
    user = _create_user(client, role="support_agent")
    token = _login(client, email=str(user["email"]))

    deactivate = client.patch(
        f"/users/{user['id']}",
        json={"is_active": False},
    )
    assert deactivate.status_code == 200
    assert deactivate.json()["is_active"] is False

    login_response = client.post(
        "/auth/login",
        data={
            "username": user["email"],
            "password": PASSWORD,
        },
    )
    assert login_response.status_code == 403
    assert login_response.json() == {"detail": "This user account is inactive."}

    stale_response = client.get("/auth/me", headers=_headers(token))
    assert stale_response.status_code == 401
    assert stale_response.json() == {
        "detail": "Authenticated user account is inactive.",
    }


def test_role_change_is_reflected_for_existing_token(
    client: TestClient,
) -> None:
    user = _create_user(client, role="support_agent")
    token = _login(client, email=str(user["email"]))

    promote = client.patch(
        f"/users/{user['id']}",
        json={"role": "supervisor"},
    )
    assert promote.status_code == 200
    assert promote.json()["role"] == "supervisor"

    me_response = client.get("/auth/me", headers=_headers(token))
    assert me_response.status_code == 200
    assert me_response.json()["user"]["role"] == "supervisor"
