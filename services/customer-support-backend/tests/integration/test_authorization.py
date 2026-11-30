from uuid import uuid4

from fastapi.testclient import TestClient


def create_user(
    client: TestClient,
    *,
    role: str,
) -> tuple[dict[str, object], str]:
    password = "StrongPassword123!"

    response = client.post(
        "/users",
        json={
            "email": f"rbac-user-{uuid4()}@example.com",
            "password": password,
            "full_name": "RBAC Test User",
            "role": role,
        },
    )

    assert response.status_code == 201

    return response.json(), password


def get_token(
    client: TestClient,
    *,
    email: str,
    password: str,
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


def test_customer_permissions(
    client: TestClient,
) -> None:
    user, password = create_user(
        client,
        role="customer",
    )

    token = get_token(
        client,
        email=str(user["email"]),
        password=password,
    )

    response = client.get(
        "/auth/permissions",
        headers={
            "Authorization": f"Bearer {token}",
        },
    )

    assert response.status_code == 200

    payload = response.json()

    assert payload["user_id"] == user["id"]
    assert payload["role"] == "customer"
    assert "ticket:create_self" in payload["permissions"]
    assert "system:admin" not in payload["permissions"]


def test_support_agent_permissions(
    client: TestClient,
) -> None:
    user, password = create_user(
        client,
        role="support_agent",
    )

    token = get_token(
        client,
        email=str(user["email"]),
        password=password,
    )

    response = client.get(
        "/auth/permissions",
        headers={
            "Authorization": f"Bearer {token}",
        },
    )

    assert response.status_code == 200

    permissions = response.json()["permissions"]

    assert "ticket:update" in permissions
    assert "message:create" in permissions
    assert "system:admin" not in permissions


def test_administrator_permissions(
    client: TestClient,
) -> None:
    user, password = create_user(
        client,
        role="administrator",
    )

    token = get_token(
        client,
        email=str(user["email"]),
        password=password,
    )

    response = client.get(
        "/auth/permissions",
        headers={
            "Authorization": f"Bearer {token}",
        },
    )

    assert response.status_code == 200

    payload = response.json()

    assert payload["role"] == "administrator"
    assert "user:create" in payload["permissions"]
    assert "ticket:assign" in payload["permissions"]
    assert "system:admin" in payload["permissions"]


def test_permissions_requires_authentication(
    anonymous_client: TestClient,
) -> None:
    response = anonymous_client.get("/auth/permissions")

    assert response.status_code == 401
