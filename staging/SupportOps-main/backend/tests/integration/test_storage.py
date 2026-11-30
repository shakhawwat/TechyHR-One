from uuid import uuid4

from fastapi.testclient import TestClient

from tests.integration.test_messages import (
    auth_headers,
    create_support_context,
)


def test_customer_cannot_download_staff_only_attachment(
    client: TestClient,
) -> None:
    context = create_support_context(client)
    customer_headers = auth_headers(client, context["customer_user"])
    storage_key = f"staff-only-{uuid4()}.png"

    staff_only = client.post(
        "/messages",
        json={
            "conversation_id": context["conversation"]["id"],
            "sender_type": "system",
            "visibility": "staff_only",
            "content": "Internal attachment.",
            "model_generated": False,
            "message_metadata": {},
            "attachments": [
                {
                    "storage_key": storage_key,
                    "file_name": "internal.png",
                    "content_type": "image/png",
                    "file_size_bytes": 100,
                }
            ],
        },
    )
    assert staff_only.status_code == 201

    response = client.get(
        f"/storage/download/{storage_key}",
        headers=customer_headers,
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Attachment not found."
