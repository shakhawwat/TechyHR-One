from uuid import uuid4

from fastapi.testclient import TestClient

from app.core.database import AsyncSessionLocal
from app.models.tenant import TenantMembershipRole
from app.models.user import UserRole
from app.schemas.user import UserCreate
from app.services.knowledge_retrieval import KnowledgeRetrievalService
from app.services.tenant import TenantService
from app.services.tenant_membership import TenantMembershipService
from app.services.user import UserService


PASSWORD = "StrongPassword123!"


async def _create_user_direct(*, role: UserRole):
    async with AsyncSessionLocal() as session:
        return await UserService(session).create_user(
            UserCreate(
                email=f"tenant-knowledge-{role.value}-{uuid4()}@example.com",
                password=PASSWORD,
                full_name="Tenant Knowledge User",
                role=role,
            )
        )


async def _create_tenant_direct(*, label: str):
    async with AsyncSessionLocal() as session:
        return await TenantService(session).create_tenant(
            name=f"Knowledge Tenant {label}",
            slug=f"knowledge-tenant-{label.lower()}-{uuid4()}",
        )


async def _create_membership_direct(*, tenant_id, user_id, role):
    async with AsyncSessionLocal() as session:
        return await TenantMembershipService(session).create_membership(
            tenant_id=tenant_id,
            user_id=user_id,
            role=role,
        )


def _login(client: TestClient, *, email: str) -> str:
    response = client.post(
        "/auth/login",
        data={"username": email, "password": PASSWORD},
    )
    assert response.status_code == 200
    return response.json()["access_token"]


def _headers(token: str, tenant_id) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "X-Tenant-ID": str(tenant_id),
    }


def _setup_admin_for_two_tenants(client: TestClient):
    admin = client.portal.call(_create_user_direct, role=UserRole.ADMINISTRATOR)
    tenant_a = client.portal.call(_create_tenant_direct, label="A")
    tenant_b = client.portal.call(_create_tenant_direct, label="B")
    for tenant in (tenant_a, tenant_b):
        client.portal.call(
            _create_membership_direct,
            tenant_id=tenant.id,
            user_id=admin.id,
            role=TenantMembershipRole.ADMINISTRATOR,
        )
    return admin, tenant_a, tenant_b, _login(client, email=admin.email)


def _document_payload(*, slug: str, marker: str, document_type: str = "refund"):
    return {
        "title": "Shared Tenant Policy",
        "slug": slug,
        "description": "Tenant scoped knowledge document.",
        "document_type": document_type,
        "source_name": "Tenant policy",
        "mime_type": "text/plain",
        "original_content": (
            f"{marker} policy marker.\n\n"
            "Customers may receive support according to this tenant policy.\n\n"
            f"Escalation handling must use {marker} only."
        ),
        "language": "en",
        "tags": ["tenant", "policy"],
        "document_metadata": {"marker": marker},
    }


def _create_document(client, *, token, tenant, slug, marker, document_type="refund"):
    response = client.post(
        "/knowledge/documents",
        headers=_headers(token, tenant.id),
        json=_document_payload(
            slug=slug,
            marker=marker,
            document_type=document_type,
        ),
    )
    assert response.status_code == 201, response.text
    return response.json()


def _activate_document(client, *, token, tenant, document_id):
    ingest = client.post(
        f"/knowledge/documents/{document_id}/ingest",
        headers=_headers(token, tenant.id),
    )
    assert ingest.status_code == 200, ingest.text
    activate = client.post(
        f"/knowledge/documents/{document_id}/activate",
        headers=_headers(token, tenant.id),
    )
    assert activate.status_code == 200, activate.text
    return activate.json()


def _create_active_document(
    client,
    *,
    token,
    tenant,
    slug,
    marker,
    document_type="refund",
):
    document = _create_document(
        client,
        token=token,
        tenant=tenant,
        slug=slug,
        marker=marker,
        document_type=document_type,
    )
    return _activate_document(
        client,
        token=token,
        tenant=tenant,
        document_id=document["id"],
    )


def test_tenant_cannot_read_or_list_other_tenant_document(client: TestClient):
    _, tenant_a, tenant_b, token = _setup_admin_for_two_tenants(client)
    doc_a = _create_document(
        client,
        token=token,
        tenant=tenant_a,
        slug="shared-policy",
        marker="TENANT_A_VISIBLE",
    )
    doc_b = _create_document(
        client,
        token=token,
        tenant=tenant_b,
        slug="shared-policy",
        marker="TENANT_B_SECRET",
    )

    assert client.get(
        f"/knowledge/documents/{doc_a['id']}",
        headers=_headers(token, tenant_a.id),
    ).status_code == 200
    assert client.get(
        f"/knowledge/documents/{doc_b['id']}",
        headers=_headers(token, tenant_a.id),
    ).status_code == 404

    listed = client.get(
        "/knowledge/documents",
        headers=_headers(token, tenant_a.id),
    )
    assert listed.status_code == 200
    assert [document["id"] for document in listed.json()] == [doc_a["id"]]


def test_search_and_vector_retrieval_do_not_cross_tenants(client: TestClient):
    _, tenant_a, tenant_b, token = _setup_admin_for_two_tenants(client)
    doc_a = _create_active_document(
        client,
        token=token,
        tenant=tenant_a,
        slug="retrieval-policy",
        marker="TENANT_A_RETRIEVAL",
    )
    doc_b = _create_active_document(
        client,
        token=token,
        tenant=tenant_b,
        slug="retrieval-policy",
        marker="TENANT_B_RETRIEVAL",
    )

    search_a = client.get(
        "/knowledge/search",
        headers=_headers(token, tenant_a.id),
        params={"q": "TENANT_B_RETRIEVAL"},
    )
    assert search_a.status_code == 200
    assert all(result["document_id"] != doc_b["id"] for result in search_a.json())

    search_a_own = client.get(
        "/knowledge/search",
        headers=_headers(token, tenant_a.id),
        params={"q": "TENANT_A_RETRIEVAL"},
    )
    assert search_a_own.status_code == 200
    assert search_a_own.json()[0]["document_id"] == doc_a["id"]

    async def retrieve_for_tenant(tenant_id):
        async with AsyncSessionLocal() as session:
            _, context = await KnowledgeRetrievalService(session).retrieve(
                intent="refund_request",
                ticket_subject="Tenant retrieval request",
                ticket_summary=None,
                triggering_message="Need help with TENANT_B_RETRIEVAL",
                tenant_id=tenant_id,
                limit=5,
            )
            return context

    context_a = client.portal.call(retrieve_for_tenant, tenant_a.id)
    assert all(item["document_id"] != doc_b["id"] for item in context_a)


def test_knowledge_readiness_is_tenant_scoped(client: TestClient):
    _, tenant_a, tenant_b, token = _setup_admin_for_two_tenants(client)
    _create_active_document(
        client,
        token=token,
        tenant=tenant_a,
        slug="readiness-policy",
        marker="TENANT_A_READY",
    )

    readiness_a = client.get(
        "/knowledge/readiness",
        headers=_headers(token, tenant_a.id),
    )
    readiness_b = client.get(
        "/knowledge/readiness",
        headers=_headers(token, tenant_b.id),
    )

    assert readiness_a.status_code == 200
    assert readiness_a.json()["ready"] is True
    assert readiness_a.json()["active_documents"] == 1
    assert readiness_b.status_code == 200
    assert readiness_b.json() == {
        "ready": False,
        "active_documents": 0,
        "usable_documents": 0,
        "usable_chunks": 0,
        "embedded_chunks": 0,
        "reason": "no_active_documents",
    }


def test_policy_lookup_is_tenant_scoped(client: TestClient):
    _, tenant_a, tenant_b, token = _setup_admin_for_two_tenants(client)
    policy_a = _create_active_document(
        client,
        token=token,
        tenant=tenant_a,
        slug="cancellation-policy",
        marker="TENANT_A_CANCEL",
        document_type="cancellation",
    )
    policy_b = _create_active_document(
        client,
        token=token,
        tenant=tenant_b,
        slug="cancellation-policy",
        marker="TENANT_B_CANCEL",
        document_type="cancellation",
    )

    async def retrieve_policy(tenant_id):
        async with AsyncSessionLocal() as session:
            _, context = await KnowledgeRetrievalService(session).retrieve(
                intent="cancellation_request",
                ticket_subject="Cancel order",
                ticket_summary=None,
                triggering_message="I need the TENANT_B_CANCEL cancellation policy.",
                tenant_id=tenant_id,
                limit=5,
            )
            return context

    context_a = client.portal.call(retrieve_policy, tenant_a.id)
    assert all(item["document_id"] != policy_b["id"] for item in context_a)
    context_b = client.portal.call(retrieve_policy, tenant_b.id)
    assert context_b[0]["document_id"] == policy_b["id"]
    assert all(item["document_id"] != policy_a["id"] for item in context_b)


def test_cross_tenant_update_ingest_archive_and_backfill_denied(client: TestClient):
    _, tenant_a, tenant_b, token = _setup_admin_for_two_tenants(client)
    doc_b = _create_document(
        client,
        token=token,
        tenant=tenant_b,
        slug="mutation-policy",
        marker="TENANT_B_MUTATION",
    )

    assert client.patch(
        f"/knowledge/documents/{doc_b['id']}",
        headers=_headers(token, tenant_a.id),
        json={"title": "Cross tenant mutation"},
    ).status_code == 404
    assert client.post(
        f"/knowledge/documents/{doc_b['id']}/ingest",
        headers=_headers(token, tenant_a.id),
    ).status_code == 404
    assert client.post(
        f"/knowledge/documents/{doc_b['id']}/archive",
        headers=_headers(token, tenant_a.id),
    ).status_code == 404

    backfill = client.post(
        "/knowledge/embeddings/backfill",
        headers=_headers(token, tenant_a.id),
    )
    assert backfill.status_code == 200


def test_same_tenant_retrieval_order_is_preserved(client: TestClient):
    _, tenant_a, _, token = _setup_admin_for_two_tenants(client)
    first = _create_active_document(
        client,
        token=token,
        tenant=tenant_a,
        slug="quality-policy",
        marker="TENANT_A_EXACT",
    )
    _create_active_document(
        client,
        token=token,
        tenant=tenant_a,
        slug="general-policy",
        marker="TENANT_A_GENERAL",
    )

    response = client.get(
        "/knowledge/search",
        headers=_headers(token, tenant_a.id),
        params={"q": "TENANT_A_EXACT"},
    )
    assert response.status_code == 200
    assert response.json()[0]["document_id"] == first["id"]
