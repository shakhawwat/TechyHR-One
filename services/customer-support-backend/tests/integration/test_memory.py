from fastapi.testclient import TestClient


def test_customer_cannot_read_internal_memory(
    client: TestClient,
) -> None:
    response = client.get("/memory/customers/00000000-0000-0000-0000-000000000000")

    assert response.status_code in {403, 404}
