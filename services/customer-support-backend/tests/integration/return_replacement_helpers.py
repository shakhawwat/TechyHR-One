from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient


RETURN_POLICY_CONTENT = (
    "Items may be returned or replaced within 30 days of delivery.\n"
    "Damaged items are eligible for return or replacement within 30 days "
    "of delivery.\n"
    "Photo evidence is not required for the initial eligibility "
    "recommendation."
)


def seed_return_replacement_policy(
    client: TestClient,
) -> dict[str, object]:
    unique_id = uuid4().hex[:8]
    slug = f"return-replacement-policy-{unique_id}"

    create_response = client.post(
        "/knowledge/documents",
        json={
            "title": (
                "Return Replacement Eligibility Policy "
                f"{unique_id}"
            ),
            "slug": slug,
            "description": (
                "Eligibility guidance for returns and replacements."
            ),
            "document_type": "refund",
            "source_name": "Support Operations",
            "mime_type": "text/plain",
            "original_content": (
                RETURN_POLICY_CONTENT
                + f"\nPolicy test reference: {unique_id}."
            ),
            "language": "en",
            "tags": [
                "return",
                "replacement",
                "damaged",
            ],
            "document_metadata": {
                "department": "support",
            },
        },
    )

    assert create_response.status_code == 201, (
        create_response.status_code,
        create_response.json(),
    )
    document = create_response.json()

    ingest_response = client.post(
        f"/knowledge/documents/{document['id']}/ingest",
    )
    assert ingest_response.status_code == 200

    activate_response = client.post(
        f"/knowledge/documents/{document['id']}/activate",
    )
    assert activate_response.status_code == 200

    return document


def historical_delivery_timestamp() -> str:
    return (datetime.now(UTC) - timedelta(days=2)).isoformat()
