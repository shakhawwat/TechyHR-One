from uuid import uuid4

from fastapi.testclient import TestClient


def create_user(
    client: TestClient,
    *,
    role: str = "customer",
) -> dict[str, object]:
    response = client.post(
        "/users",
        json={
            "email": f"user-{uuid4()}@example.com",
            "password": "StrongPassword123!",
            "full_name": "Customer Test User",
            "role": role,
        },
    )

    assert response.status_code == 201
    return response.json()


def test_create_get_update_customer(
    client: TestClient,
) -> None:
    user = create_user(client)

    create_response = client.post(
        "/customers",
        json={
            "user_id": user["id"],
            "external_customer_id": f"EXT-{uuid4()}",
            "phone": "+8801700000000",
            "metadata_json": {
                "source": "integration-test",
            },
        },
    )

    assert create_response.status_code == 201

    customer = create_response.json()

    assert customer["user_id"] == user["id"]
    assert customer["phone"] == "+8801700000000"
    assert customer["risk_flag"] is False
    assert customer["metadata_json"] == {
        "source": "integration-test",
    }

    customer_id = customer["id"]

    get_response = client.get(
        f"/customers/{customer_id}",
    )

    assert get_response.status_code == 200
    assert get_response.json()["id"] == customer_id

    by_user_response = client.get(
        f"/customers/by-user/{user['id']}",
    )

    assert by_user_response.status_code == 200
    assert by_user_response.json()["id"] == customer_id

    update_response = client.patch(
        f"/customers/{customer_id}",
        json={
            "phone": "+8801800000000",
            "risk_flag": True,
            "metadata_json": {
                "source": "integration-test",
                "review_required": True,
            },
        },
    )

    assert update_response.status_code == 200
    assert update_response.json()["phone"] == "+8801800000000"
    assert update_response.json()["risk_flag"] is True
    assert update_response.json()["metadata_json"][
        "review_required"
    ] is True


def test_duplicate_customer_profile_returns_409(
    client: TestClient,
) -> None:
    user = create_user(client)

    first_response = client.post(
        "/customers",
        json={
            "user_id": user["id"],
            "metadata_json": {},
        },
    )

    assert first_response.status_code == 201

    duplicate_response = client.post(
        "/customers",
        json={
            "user_id": user["id"],
            "metadata_json": {},
        },
    )

    assert duplicate_response.status_code == 409
    assert duplicate_response.json() == {
        "detail": "This user already has a customer profile.",
    }


def test_non_customer_user_is_rejected(
    client: TestClient,
) -> None:
    user = create_user(
        client,
        role="support_agent",
    )

    response = client.post(
        "/customers",
        json={
            "user_id": user["id"],
            "metadata_json": {},
        },
    )

    assert response.status_code == 422
    assert response.json() == {
        "detail": (
            "Only users with the customer role can have "
            "a customer profile."
        ),
    }


def test_missing_customer_returns_404(
    client: TestClient,
) -> None:
    response = client.get(
        f"/customers/{uuid4()}",
    )

    assert response.status_code == 404
    assert response.json() == {
        "detail": "Customer not found.",
    }
