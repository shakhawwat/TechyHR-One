from datetime import datetime, timezone
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.knowledge_chunk import KnowledgeChunk
from app.models.knowledge_document import (
    KnowledgeDocument,
    KnowledgeDocumentStatus,
)
from app.models.tenant import LEGACY_TENANT_ID
from app.services.knowledge_retrieval import KnowledgeRetrievalService


PASSWORD = "StrongPassword123!"


def create_user(
    client: TestClient,
    *,
    role: str,
) -> dict[str, object]:
    response = client.post(
        "/users",
        json={
            "email": f"knowledge-{uuid4()}@example.com",
            "password": PASSWORD,
            "full_name": "Knowledge Test User",
            "role": role,
        },
    )

    assert response.status_code == 201
    return response.json()


def headers_for(
    client: TestClient,
    user: dict[str, object],
    *,
    tenant_id: str | None = None,
) -> dict[str, str]:
    response = client.post(
        "/auth/login",
        data={
            "username": user["email"],
            "password": PASSWORD,
        },
    )

    assert response.status_code == 200

    headers = {
        "Authorization": (
            f"Bearer {response.json()['access_token']}"
        ),
    }
    if tenant_id is not None:
        headers["X-Tenant-ID"] = tenant_id
    return headers


def create_workspace_headers(
    client: TestClient,
) -> dict[str, str]:
    user = create_user(
        client,
        role="administrator",
    )
    auth_headers = headers_for(
        client,
        user,
    )
    response = client.post(
        "/workspaces",
        headers=auth_headers,
        json={
            "name": f"Knowledge Readiness {uuid4().hex[:8]}",
        },
    )
    assert response.status_code == 201, response.text
    return headers_for(
        client,
        user,
        tenant_id=response.json()["tenant"]["id"],
    )


def document_payload(
    *,
    slug: str,
    content: str,
    title: str = "Refund Policy",
    document_type: str = "refund",
) -> dict[str, object]:
    unique_content = (
        f"{content}\n\n"
        f"Test document reference: {slug}."
    )

    return {
        "title": title,
        "slug": slug,
        "description": "Customer refund rules.",
        "document_type": document_type,
        "source_name": "Internal support policy",
        "mime_type": "text/plain",
        "original_content": unique_content,
        "language": "en",
        "tags": [
            "refund",
            "payments",
        ],
        "document_metadata": {
            "department": "support",
        },
    }


def create_ingested_active_document(
    client: TestClient,
    *,
    slug: str,
    content: str,
    title: str = "Refund Policy",
    document_type: str = "refund",
    headers: dict[str, str] | None = None,
) -> dict[str, object]:
    create_response = client.post(
        "/knowledge/documents",
        headers=headers,
        json=document_payload(
            slug=slug,
            content=content,
            title=title,
            document_type=document_type,
        ),
    )
    assert create_response.status_code == 201
    document = create_response.json()

    ingest_response = client.post(
        f"/knowledge/documents/{document['id']}/ingest",
        headers=headers,
    )
    assert ingest_response.status_code == 200

    activate_response = client.post(
        f"/knowledge/documents/{document['id']}/activate",
        headers=headers,
    )
    assert activate_response.status_code == 200
    return activate_response.json()


async def _force_document_status(
    *,
    document_id: str,
    status: KnowledgeDocumentStatus,
) -> None:
    async with AsyncSessionLocal() as session:
        document = await session.get(
            KnowledgeDocument,
            UUID(document_id),
        )
        assert document is not None
        document.status = status
        if status == KnowledgeDocumentStatus.ACTIVE:
            document.activated_at = datetime.now(timezone.utc)
        await session.commit()


async def _clear_embeddings(
    *,
    document_id: str,
) -> None:
    async with AsyncSessionLocal() as session:
        chunks = list(
            (
                await session.execute(
                    select(KnowledgeChunk).where(
                        KnowledgeChunk.document_id
                        == UUID(document_id)
                    )
                )
            )
            .scalars()
            .all()
        )
        assert chunks

        for chunk in chunks:
            chunk.embedding = None
            chunk.embedding_model = None
            chunk.embedded_at = None

        await session.commit()


def test_knowledge_readiness_without_documents_is_not_ready(
    client: TestClient,
) -> None:
    headers = create_workspace_headers(client)

    response = client.get(
        "/knowledge/readiness",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json() == {
        "ready": False,
        "active_documents": 0,
        "usable_documents": 0,
        "usable_chunks": 0,
        "embedded_chunks": 0,
        "reason": "no_active_documents",
    }


def test_knowledge_readiness_ignores_inactive_document(
    client: TestClient,
) -> None:
    headers = create_workspace_headers(client)

    document = client.post(
        "/knowledge/documents",
        headers=headers,
        json=document_payload(
            slug=f"inactive-readiness-{uuid4().hex[:8]}",
            content=(
                "Draft policy content should not make onboarding "
                "knowledge ready."
            ),
        ),
    )
    assert document.status_code == 201

    readiness = client.get(
        "/knowledge/readiness",
        headers=headers,
    )

    assert readiness.status_code == 200
    assert readiness.json()["ready"] is False
    assert readiness.json()["active_documents"] == 0
    assert readiness.json()["reason"] == "no_active_documents"


def test_knowledge_readiness_ignores_archived_document(
    client: TestClient,
) -> None:
    headers = create_workspace_headers(client)

    document = create_ingested_active_document(
        client,
        slug=f"archived-readiness-{uuid4().hex[:8]}",
        content=(
            "Archived policy content should not make onboarding "
            "knowledge ready."
        ),
        headers=headers,
    )

    archived = client.post(
        f"/knowledge/documents/{document['id']}/archive",
        headers=headers,
    )
    assert archived.status_code == 200

    readiness = client.get(
        "/knowledge/readiness",
        headers=headers,
    )

    assert readiness.status_code == 200
    assert readiness.json()["ready"] is False
    assert readiness.json()["active_documents"] == 0
    assert readiness.json()["reason"] == "no_active_documents"


def test_knowledge_readiness_requires_usable_chunks(
    client: TestClient,
) -> None:
    headers = create_workspace_headers(client)

    document = client.post(
        "/knowledge/documents",
        headers=headers,
        json=document_payload(
            slug=f"no-chunks-readiness-{uuid4().hex[:8]}",
            content=(
                "This document is force-activated without chunks "
                "to verify readiness stays honest."
            ),
        ),
    )
    assert document.status_code == 201
    client.portal.call(
        _force_document_status,
        document_id=document.json()["id"],
        status=KnowledgeDocumentStatus.ACTIVE,
    )

    readiness = client.get(
        "/knowledge/readiness",
        headers=headers,
    )

    assert readiness.status_code == 200
    assert readiness.json()["ready"] is False
    assert readiness.json()["active_documents"] == 1
    assert readiness.json()["usable_documents"] == 0
    assert readiness.json()["usable_chunks"] == 0
    assert readiness.json()["reason"] == "no_usable_chunks"


def test_knowledge_readiness_reports_active_usable_chunks(
    client: TestClient,
) -> None:
    headers = create_workspace_headers(client)

    document = create_ingested_active_document(
        client,
        slug=f"usable-readiness-{uuid4().hex[:8]}",
        content=(
            "Usable policy content gives AI enough support "
            "knowledge to start onboarding readiness."
        ),
        headers=headers,
    )

    readiness = client.get(
        "/knowledge/readiness",
        headers=headers,
    )

    assert readiness.status_code == 200
    payload = readiness.json()
    assert payload["ready"] is True
    assert payload["active_documents"] == 1
    assert payload["usable_documents"] == 1
    assert payload["usable_chunks"] == len(document["chunks"])
    assert payload["embedded_chunks"] == len(document["chunks"])
    assert payload["reason"] == "ready"


def test_knowledge_readiness_allows_lexical_fallback_without_embeddings(
    client: TestClient,
) -> None:
    headers = create_workspace_headers(client)

    document = create_ingested_active_document(
        client,
        slug=f"lexical-readiness-{uuid4().hex[:8]}",
        content=(
            "Lexical fallback policy content can still support "
            "retrieval when stored embeddings are unavailable."
        ),
        headers=headers,
    )
    client.portal.call(
        _clear_embeddings,
        document_id=document["id"],
    )

    readiness = client.get(
        "/knowledge/readiness",
        headers=headers,
    )

    assert readiness.status_code == 200
    payload = readiness.json()
    assert payload["ready"] is True
    assert payload["usable_chunks"] == len(document["chunks"])
    assert payload["embedded_chunks"] == 0
    assert payload["reason"] == "ready"


def test_create_ingest_activate_and_search(
    client: TestClient,
) -> None:
    create_response = client.post(
        "/knowledge/documents",
        json=document_payload(
            slug=f"refund-policy-{uuid4().hex[:8]}",
            content=(
                "Refund Eligibility:\n\n"
                "Customers may request a refund within 30 days "
                "of delivery when the product is unused.\n\n"
                "Payment Handling:\n\n"
                "Approved refunds are returned to the original "
                "payment method."
            ),
        ),
    )

    assert create_response.status_code == 201
    document = create_response.json()

    assert document["status"] == "draft"
    assert document["version"] == 1
    assert document["chunks"] == []

    ingest_response = client.post(
        f"/knowledge/documents/{document['id']}/ingest",
    )

    assert ingest_response.status_code == 200

    ingested = ingest_response.json()

    assert ingested["chunks_created"] >= 2
    assert len(ingested["document"]["chunks"]) >= 2

    activate_response = client.post(
        f"/knowledge/documents/{document['id']}/activate",
    )

    assert activate_response.status_code == 200
    assert activate_response.json()["status"] == "active"

    search_response = client.get(
        "/knowledge/search",
        params={
            "q": "original payment method",
        },
    )

    assert search_response.status_code == 200
    assert len(search_response.json()) >= 1
    assert (
        "original payment method"
        in search_response.json()[0]["content"]
    )


def test_duplicate_content_is_rejected(
    client: TestClient,
) -> None:
    content = (
        "Customers can cancel an order before fulfillment begins."
    )
    slug = f"duplicate-content-{uuid4().hex[:8]}"

    first = client.post(
        "/knowledge/documents",
        json=document_payload(
            slug=slug,
            content=content,
            title="Cancellation Policy One",
        ),
    )

    assert first.status_code == 201

    second = client.post(
        "/knowledge/documents",
        json=document_payload(
            slug=slug,
            content=content,
            title="Cancellation Policy Two",
        ),
    )

    assert second.status_code == 409


def test_new_slug_version_is_incremented(
    client: TestClient,
) -> None:
    slug = f"shipping-policy-{uuid4().hex[:8]}"

    first = client.post(
        "/knowledge/documents",
        json=document_payload(
            slug=slug,
            content=(
                "Version one shipping guidance for delayed orders."
            ),
            title="Shipping Policy",
        ),
    )

    second = client.post(
        "/knowledge/documents",
        json=document_payload(
            slug=slug,
            content=(
                "Version two shipping guidance with updated "
                "carrier escalation rules."
            ),
            title="Shipping Policy",
        ),
    )

    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["version"] == 1
    assert second.json()["version"] == 2


def test_activation_archives_previous_version(
    client: TestClient,
) -> None:
    slug = f"payment-policy-{uuid4().hex[:8]}"

    first = client.post(
        "/knowledge/documents",
        json=document_payload(
            slug=slug,
            content=(
                "Old payment policy requiring manual review."
            ),
        ),
    ).json()

    second = client.post(
        "/knowledge/documents",
        json=document_payload(
            slug=slug,
            content=(
                "New payment policy requiring secure verification."
            ),
        ),
    ).json()

    for document in [first, second]:
        ingest = client.post(
            f"/knowledge/documents/{document['id']}/ingest",
        )
        assert ingest.status_code == 200

    first_activate = client.post(
        f"/knowledge/documents/{first['id']}/activate",
    )
    assert first_activate.status_code == 200

    second_activate = client.post(
        f"/knowledge/documents/{second['id']}/activate",
    )
    assert second_activate.status_code == 200

    first_get = client.get(
        f"/knowledge/documents/{first['id']}",
    )

    assert first_get.status_code == 200
    assert first_get.json()["status"] == "archived"
    assert second_activate.json()["status"] == "active"


def test_active_document_cannot_be_edited(
    client: TestClient,
) -> None:
    document = client.post(
        "/knowledge/documents",
        json=document_payload(
            slug=f"active-policy-{uuid4().hex[:8]}",
            content=(
                "Active policy content for editing restrictions."
            ),
        ),
    ).json()

    client.post(
        f"/knowledge/documents/{document['id']}/ingest",
    )

    client.post(
        f"/knowledge/documents/{document['id']}/activate",
    )

    response = client.patch(
        f"/knowledge/documents/{document['id']}",
        json={
            "title": "Changed Active Policy",
        },
    )

    assert response.status_code == 422


def test_customer_cannot_access_knowledge_base(
    client: TestClient,
) -> None:
    customer = create_user(
        client,
        role="customer",
    )

    headers = headers_for(
        client,
        customer,
    )

    list_response = client.get(
        "/knowledge/documents",
        headers=headers,
    )

    search_response = client.get(
        "/knowledge/search",
        headers=headers,
        params={
            "q": "refund",
        },
    )

    create_response = client.post(
        "/knowledge/documents",
        headers=headers,
        json=document_payload(
            slug=f"blocked-policy-{uuid4().hex[:8]}",
            content="Customers must not create policy documents.",
        ),
    )

    assert list_response.status_code == 403
    assert search_response.status_code == 403
    assert create_response.status_code == 403


def test_support_agent_can_search_but_cannot_create(
    client: TestClient,
) -> None:
    document = client.post(
        "/knowledge/documents",
        json=document_payload(
            slug=f"support-search-{uuid4().hex[:8]}",
            content=(
                "Tracking numbers become available after shipment."
            ),
        ),
    ).json()

    client.post(
        f"/knowledge/documents/{document['id']}/ingest",
    )
    client.post(
        f"/knowledge/documents/{document['id']}/activate",
    )

    agent = create_user(
        client,
        role="support_agent",
    )

    headers = headers_for(
        client,
        agent,
    )

    search_response = client.get(
        "/knowledge/search",
        headers=headers,
        params={
            "q": "tracking numbers",
        },
    )

    create_response = client.post(
        "/knowledge/documents",
        headers=headers,
        json=document_payload(
            slug=f"blocked-agent-{uuid4().hex[:8]}",
            content=(
                "Support agents cannot directly publish policy."
            ),
        ),
    )

    assert search_response.status_code == 200
    assert len(search_response.json()) >= 1
    assert create_response.status_code == 403


def test_search_ignores_draft_documents(
    client: TestClient,
) -> None:
    unique_phrase = f"draft-only-{uuid4().hex}"

    document = client.post(
        "/knowledge/documents",
        json=document_payload(
            slug=f"draft-search-{uuid4().hex[:8]}",
            content=(
                f"This contains {unique_phrase} and is not active."
            ),
        ),
    ).json()

    client.post(
        f"/knowledge/documents/{document['id']}/ingest",
    )

    response = client.get(
        "/knowledge/search",
        params={
            "q": unique_phrase,
        },
    )

    assert response.status_code == 200

    results = response.json()

    returned_document_ids = {
        result["document_id"]
        for result in results
    }

    assert document["id"] not in returned_document_ids

    returned_contents = [
        result["content"]
        for result in results
    ]

    assert all(
        unique_phrase not in content
        for content in returned_contents
    )


def test_hybrid_search_returns_vector_scores(
    client: TestClient,
) -> None:
    unique_reference = uuid4().hex[:8]

    create_response = client.post(
        "/knowledge/documents",
        json=document_payload(
            slug=f"semantic-refund-{unique_reference}",
            content=(
                "Reimbursements are issued back to the same "
                "financial instrument used during checkout."
            ),
            title="Semantic Refund Guidance",
        ),
    )

    assert create_response.status_code == 201
    document = create_response.json()

    ingest_response = client.post(
        f"/knowledge/documents/{document['id']}/ingest",
    )
    assert ingest_response.status_code == 200

    activate_response = client.post(
        f"/knowledge/documents/{document['id']}/activate",
    )
    assert activate_response.status_code == 200

    search_response = client.get(
        "/knowledge/search",
        params={
            "q": "refund original payment method",
        },
    )

    assert search_response.status_code == 200
    results = search_response.json()

    assert len(results) >= 1
    assert results[0]["score"] >= 0
    assert results[0]["vector_score"] >= 0
    assert "lexical_score" in results[0]
    assert "vector_score" in results[0]


def test_return_replacement_retrieval_prioritizes_relevant_policy_with_distractors(
    client: TestClient,
) -> None:
    unique_reference = uuid4().hex[:8]

    create_ingested_active_document(
        client,
        slug=f"irrelevant-refund-{unique_reference}",
        title="Irrelevant Refund Login Guidance",
        document_type="refund",
        content=(
            "If a user cannot sign into their account, refunds are "
            "returned to the payment method only after account recovery."
        ),
    )
    create_ingested_active_document(
        client,
        slug=f"shipping-delay-guidance-{unique_reference}",
        title="Shipping Delay Guidance",
        document_type="shipping",
        content=(
            "When a package is delayed, support should verify the "
            "tracking number and latest carrier scan before promising "
            "a replacement."
        ),
    )
    policy = create_ingested_active_document(
        client,
        slug=f"return-replacement-policy-{unique_reference}",
        title="Return Replacement Eligibility Policy",
        document_type="refund",
        content=(
            f"Eligibility marker SO-{unique_reference}.\n"
            "Items may be returned or replaced within 30 days of "
            "delivery.\n"
            "Damaged items are eligible for return or replacement "
            "within 30 days of delivery.\n"
            "Photo evidence is not required for the initial eligibility "
            "recommendation."
        ),
    )

    async def retrieve_context() -> list[dict[str, object]]:
        async with AsyncSessionLocal() as session:
            _, context = await KnowledgeRetrievalService(session).retrieve(
                intent="return_replacement_request",
                ticket_subject="Need a return or replacement",
                ticket_summary=None,
                triggering_message=(
                    "I received a damaged item in order "
                    f"SO-{unique_reference}. Eligibility marker "
                    f"{unique_reference}."
                ),
                tenant_id=LEGACY_TENANT_ID,
                limit=3,
            )
            return context

    assert client.portal is not None
    context = client.portal.call(retrieve_context)

    assert context
    assert context[0]["document_id"] == policy["id"]
    assert context[0]["document_slug"] == policy["slug"]
    assert context[0]["document_type"] == "refund"
    assert "Damaged items are eligible" in context[0]["content"]
    assert context[0]["lexical_score"] >= 1.0


def test_embedding_backfill_requires_administrator(
    client: TestClient,
) -> None:
    support_agent = create_user(
        client,
        role="support_agent",
    )

    response = client.post(
        "/knowledge/embeddings/backfill",
        headers=headers_for(
            client,
            support_agent,
        ),
    )

    assert response.status_code == 403
