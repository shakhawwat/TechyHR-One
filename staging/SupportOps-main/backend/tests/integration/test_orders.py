import uuid
from uuid import uuid4

from fastapi.testclient import TestClient


def create_customer(client: TestClient) -> dict[str, object]:
    user_response = client.post(
        "/users",
        json={
            "email": f"order-user-{uuid4()}@example.com",
            "password": "StrongPassword123!",
            "full_name": "Order Test Customer",
            "role": "customer",
        },
    )

    assert user_response.status_code == 201
    user = user_response.json()

    customer_response = client.post(
        "/customers",
        json={
            "user_id": user["id"],
            "external_customer_id": f"EXT-{uuid4()}",
            "metadata_json": {},
        },
    )

    assert customer_response.status_code == 201
    return customer_response.json()


def test_create_get_list_and_update_order(
    client: TestClient,
) -> None:
    customer = create_customer(client)
    order_number = f"SO-{uuid4()}"

    create_response = client.post(
        "/orders",
        json={
            "customer_id": customer["id"],
            "order_number": order_number,
            "currency": "usd",
            "shipping_amount": "5.00",
            "tax_amount": "12.00",
            "items": [
                {
                    "product_id": "prod-001",
                    "product_name": "Wireless Headphones",
                    "sku": "WH-001",
                    "quantity": 2,
                    "unit_price": "59.99",
                },
                {
                    "product_id": "prod-002",
                    "product_name": "USB Cable",
                    "sku": "USB-001",
                    "quantity": 1,
                    "unit_price": "9.99",
                },
            ],
        },
    )

    assert create_response.status_code == 201

    order = create_response.json()

    assert order["currency"] == "USD"
    assert order["subtotal_amount"] == "129.97"
    assert order["shipping_amount"] == "5.00"
    assert order["tax_amount"] == "12.00"
    assert order["total_amount"] == "146.97"
    assert len(order["items"]) == 2
    assert order["items"][0]["total_price"] == "119.98"

    order_id = order["id"]

    get_response = client.get(f"/orders/{order_id}")
    assert get_response.status_code == 200

    number_response = client.get(
        f"/orders/by-number/{order_number}",
    )
    assert number_response.status_code == 200
    assert number_response.json()["id"] == order_id

    list_response = client.get(
        f"/orders/customer/{customer['id']}",
    )
    assert list_response.status_code == 200
    assert len(list_response.json()) == 1

    update_response = client.patch(
        f"/orders/{order_id}",
        json={
            "status": "confirmed",
            "payment_status": "paid",
            "fulfillment_status": "processing",
        },
    )

    assert update_response.status_code == 200
    assert update_response.json()["status"] == "confirmed"
    assert update_response.json()["payment_status"] == "paid"
    assert (
        update_response.json()["fulfillment_status"]
        == "processing"
    )


def test_duplicate_order_number_returns_409(
    client: TestClient,
) -> None:
    customer = create_customer(client)
    order_number = f"SO-{uuid4()}"

    payload = {
        "customer_id": customer["id"],
        "order_number": order_number,
        "currency": "USD",
        "shipping_amount": "0.00",
        "tax_amount": "0.00",
        "items": [
            {
                "product_name": "Test Product",
                "sku": "TEST-001",
                "quantity": 1,
                "unit_price": "20.00",
            }
        ],
    }

    first_response = client.post("/orders", json=payload)
    assert first_response.status_code == 201

    duplicate_response = client.post("/orders", json=payload)
    assert duplicate_response.status_code == 409
    assert duplicate_response.json() == {
        "detail": "An order with this order number already exists.",
    }


def test_order_for_missing_customer_returns_404(
    client: TestClient,
) -> None:
    response = client.post(
        "/orders",
        json={
            "customer_id": str(uuid4()),
            "order_number": f"SO-{uuid4()}",
            "currency": "USD",
            "shipping_amount": "0.00",
            "tax_amount": "0.00",
            "items": [
                {
                    "product_name": "Test Product",
                    "sku": "TEST-002",
                    "quantity": 1,
                    "unit_price": "20.00",
                }
            ],
        },
    )

    assert response.status_code == 404
    assert response.json() == {
        "detail": "Customer not found.",
    }


def test_create_and_get_order_with_tracking_number(
    client: TestClient,
) -> None:
    customer = create_customer(client)

    tracking_number = (
        f"TRK-{uuid.uuid4().hex[:12].upper()}"
    )
    order_number = (
        f"SO-{uuid.uuid4().hex[:10].upper()}"
    )

    response = client.post(
        "/orders",
        json={
            "customer_id": customer["id"],
            "order_number": order_number,
            "tracking_number": tracking_number,
            "currency": "USD",
            "shipping_amount": "5.00",
            "tax_amount": "2.00",
            "items": [
                {
                    "product_id": "PROD-TRACK-1",
                    "product_name": "Tracked Test Product",
                    "sku": "SKU-TRACK-1",
                    "quantity": 1,
                    "unit_price": "25.00",
                }
            ],
        },
    )

    assert response.status_code == 201
    payload = response.json()

    assert payload["tracking_number"] == tracking_number
    assert payload["order_number"] == order_number


def test_order_number_lookup_is_case_insensitive(
    client: TestClient,
) -> None:
    customer = create_customer(client)

    create_response = client.post(
        "/orders",
        json={
            "customer_id": customer["id"],
            "order_number": (
                f"SO-Case-{uuid4().hex[:12]}"
            ),
            "currency": "USD",
            "shipping_amount": "0.00",
            "tax_amount": "0.00",
            "items": [
                {
                    "product_name": "Case Test",
                    "sku": f"SKU-{uuid4()}",
                    "quantity": 1,
                    "unit_price": "10.00",
                }
            ],
        },
    )

    assert create_response.status_code == 201
    order = create_response.json()

    response = client.get(
        "/orders/by-number/"
        + order["order_number"].upper()
    )

    assert response.status_code == 200
    assert response.json()["id"] == order["id"]
