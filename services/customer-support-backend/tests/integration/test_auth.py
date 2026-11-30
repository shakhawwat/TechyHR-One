from uuid import uuid4

from fastapi.testclient import TestClient


def create_auth_user(
    client: TestClient,
) -> tuple[dict[str, object], str]:
    password = "StrongPassword123!"

    response = client.post(
        "/users",
        json={
            "email": f"auth-user-{uuid4()}@example.com",
            "password": password,
            "full_name": "Authentication Test User",
            "role": "customer",
        },
    )

    assert response.status_code == 201

    return response.json(), password


def login(
    client: TestClient,
    *,
    email: str,
    password: str,
):
    return client.post(
        "/auth/login",
        data={
            "username": email,
            "password": password,
        },
    )


def test_login_and_get_current_user(
    client: TestClient,
) -> None:
    user, password = create_auth_user(client)

    login_response = login(
        client,
        email=str(user["email"]),
        password=password,
    )

    assert login_response.status_code == 200

    token_response = login_response.json()

    assert token_response["token_type"] == "bearer"
    assert token_response["access_token"]
    assert token_response["expires_in"] == 1800

    me_response = client.get(
        "/auth/me",
        headers={
            "Authorization": (
                f"Bearer {token_response['access_token']}"
            ),
        },
    )

    assert me_response.status_code == 200

    authenticated_user = me_response.json()["user"]

    assert authenticated_user["id"] == user["id"]
    assert authenticated_user["email"] == user["email"]
    assert authenticated_user["role"] == "customer"
    assert "password" not in authenticated_user
    assert "hashed_password" not in authenticated_user


def test_login_with_wrong_password_returns_401(
    client: TestClient,
) -> None:
    user, _ = create_auth_user(client)

    response = login(
        client,
        email=str(user["email"]),
        password="IncorrectPassword123!",
    )

    assert response.status_code == 401
    assert response.json() == {
        "detail": "Incorrect email or password.",
    }

    assert response.headers["www-authenticate"] == "Bearer"


def test_login_with_unknown_email_returns_401(
    client: TestClient,
) -> None:
    response = login(
        client,
        email=f"missing-{uuid4()}@example.com",
        password="StrongPassword123!",
    )

    assert response.status_code == 401
    assert response.json() == {
        "detail": "Incorrect email or password.",
    }


def test_auth_me_without_token_returns_401(
    anonymous_client: TestClient,
) -> None:
    response = anonymous_client.get("/auth/me")

    assert response.status_code == 401


def test_auth_me_with_invalid_token_returns_401(
    anonymous_client: TestClient,
) -> None:
    response = anonymous_client.get(
        "/auth/me",
        headers={
            "Authorization": "Bearer invalid-token",
        },
    )

    assert response.status_code == 401
    assert response.json() == {
        "detail": "Authentication token is invalid.",
    }
