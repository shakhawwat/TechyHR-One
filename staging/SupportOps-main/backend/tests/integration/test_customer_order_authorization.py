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
            "email": f"ownership-user-{uuid4()}@example.com",
            "password": password,
            "full_name": "Ownership Test User",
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


def auth_headers(token: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
    }


def create_customer(
    client: TestClient,
    user_id: str,
) -> dict[str, object]:
    response = client.post(
        "/customers",
        json={
            "user_id": user_id,
            "external_customer_id": f"EXT-{uuid4()}",
            "metadata_json": {},
        },
    )

    assert response.status_code == 201
    return response.json()


def create_order(
    client: TestClient,
    customer_id: str,
) -> dict[str, object]:
    response = client.post(
        "/orders",
        json={
            "customer_id": customer_id,
            "order_number": f"AUTH-{uuid4()}",
            "currency": "USD",
            "shipping_amount": "0.00",
            "tax_amount": "0.00",
            "items": [
                {
                    "product_name": "Authorization Test Product",
                    "sku": f"SKU-{uuid4()}",
                    "quantity": 1,
                    "unit_price": "25.00",
                }
            ],
        },
    )

    assert response.status_code == 201
    return response.json()


def test_customer_can_read_own_profile_and_order(
    client: TestClient,
) -> None:
    user, password = create_user(
        client,
        role="customer",
    )
    customer = create_customer(client, str(user["id"]))
    order = create_order(client, str(customer["id"]))

    token = get_token(
        client,
        email=str(user["email"]),
        password=password,
    )

    headers = auth_headers(token)

    profile_response = client.get(
        f"/customers/{customer['id']}",
        headers=headers,
    )

    order_response = client.get(
        f"/orders/{order['id']}",
        headers=headers,
    )

    list_response = client.get(
        f"/orders/customer/{customer['id']}",
        headers=headers,
    )

    assert profile_response.status_code == 200
    assert order_response.status_code == 200
    assert list_response.status_code == 200
    assert len(list_response.json()) == 1


def test_customer_cannot_read_another_customers_data(
    client: TestClient,
) -> None:
    first_user, first_password = create_user(
        client,
        role="customer",
    )
    second_user, _ = create_user(
        client,
        role="customer",
    )

    first_customer = create_customer(
        client,
        str(first_user["id"]),
    )
    second_customer = create_customer(
        client,
        str(second_user["id"]),
    )
    second_order = create_order(
        client,
        str(second_customer["id"]),
    )

    token = get_token(
        client,
        email=str(first_user["email"]),
        password=first_password,
    )

    headers = auth_headers(token)

    profile_response = client.get(
        f"/customers/{second_customer['id']}",
        headers=headers,
    )

    order_response = client.get(
        f"/orders/{second_order['id']}",
        headers=headers,
    )

    list_response = client.get(
        f"/orders/customer/{second_customer['id']}",
        headers=headers,
    )

    expected_error = {
        "detail": (
            "You do not have permission to access this customer."
        ),
    }

    assert profile_response.status_code == 403
    assert profile_response.json() == expected_error

    assert order_response.status_code == 403
    assert order_response.json() == expected_error

    assert list_response.status_code == 403
    assert list_response.json() == expected_error

    own_profile_response = client.get(
        f"/customers/{first_customer['id']}",
        headers=headers,
    )

    assert own_profile_response.status_code == 200


def test_customer_cannot_create_or_update_orders(
    client: TestClient,
) -> None:
    user, password = create_user(
        client,
        role="customer",
    )
    customer = create_customer(client, str(user["id"]))
    order = create_order(client, str(customer["id"]))

    token = get_token(
        client,
        email=str(user["email"]),
        password=password,
    )

    headers = auth_headers(token)

    create_response = client.post(
        "/orders",
        headers=headers,
        json={
            "customer_id": customer["id"],
            "order_number": f"DENIED-{uuid4()}",
            "currency": "USD",
            "shipping_amount": "0.00",
            "tax_amount": "0.00",
            "items": [
                {
                    "product_name": "Denied Product",
                    "sku": f"SKU-{uuid4()}",
                    "quantity": 1,
                    "unit_price": "10.00",
                }
            ],
        },
    )

    update_response = client.patch(
        f"/orders/{order['id']}",
        headers=headers,
        json={
            "status": "confirmed",
        },
    )

    assert create_response.status_code == 403
    assert update_response.status_code == 403


def test_support_agent_can_read_but_not_modify(
    client: TestClient,
) -> None:
    customer_user, _ = create_user(
        client,
        role="customer",
    )
    customer = create_customer(
        client,
        str(customer_user["id"]),
    )
    order = create_order(client, str(customer["id"]))

    agent, password = create_user(
        client,
        role="support_agent",
    )

    token = get_token(
        client,
        email=str(agent["email"]),
        password=password,
    )

    headers = auth_headers(token)

    customer_response = client.get(
        f"/customers/{customer['id']}",
        headers=headers,
    )

    order_response = client.get(
        f"/orders/{order['id']}",
        headers=headers,
    )

    update_response = client.patch(
        f"/orders/{order['id']}",
        headers=headers,
        json={
            "status": "confirmed",
        },
    )

    assert customer_response.status_code == 200
    assert order_response.status_code == 200
    assert update_response.status_code == 403
