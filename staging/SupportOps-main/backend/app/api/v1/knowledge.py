import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db_session
from app.core.tenant_context import (
    TenantAdministratorContext,
    TenantStaffContext,
)
from app.models.knowledge_document import (
    KnowledgeDocumentStatus,
    KnowledgeDocumentType,
)
from app.schemas.knowledge import (
    EmbeddingBackfillResponse,
    KnowledgeDocumentCreate,
    KnowledgeDocumentRead,
    KnowledgeDocumentUpdate,
    KnowledgeIngestionResponse,
    KnowledgeReadinessRead,
    KnowledgeSearchResult,
)
from app.services.embedding_backfill import (
    EmbeddingBackfillService,
)
from app.services.knowledge import KnowledgeService


router = APIRouter(
    prefix="/knowledge",
    tags=["Knowledge Base"],
)

DatabaseSession = Annotated[
    AsyncSession,
    Depends(get_db_session),
]


@router.post(
    "/documents",
    response_model=KnowledgeDocumentRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_document(
    payload: KnowledgeDocumentCreate,
    session: DatabaseSession,
    auth_context: TenantAdministratorContext,
) -> KnowledgeDocumentRead:
    document = await KnowledgeService(
        session,
    ).create_document(
        payload=payload,
        created_by_id=auth_context.user.id,
        tenant_id=auth_context.tenant.id,
    )

    return KnowledgeDocumentRead.model_validate(document)


@router.get(
    "/readiness",
    response_model=KnowledgeReadinessRead,
)
async def get_knowledge_readiness(
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> KnowledgeReadinessRead:
    return await KnowledgeService(
        session,
    ).get_readiness(
        tenant_id=auth_context.tenant.id,
    )


@router.get(
    "/documents",
    response_model=list[KnowledgeDocumentRead],
)
async def list_documents(
    session: DatabaseSession,
    auth_context: TenantStaffContext,
    document_status: KnowledgeDocumentStatus | None = Query(
        default=None,
        alias="status",
    ),
    document_type: KnowledgeDocumentType | None = None,
) -> list[KnowledgeDocumentRead]:
    documents = await KnowledgeService(
        session,
    ).list_documents(
        status=document_status,
        document_type=document_type,
        tenant_id=auth_context.tenant.id,
    )

    return [
        KnowledgeDocumentRead.model_validate(document)
        for document in documents
    ]


@router.get(
    "/documents/{document_id}",
    response_model=KnowledgeDocumentRead,
)
async def get_document(
    document_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> KnowledgeDocumentRead:
    document = await KnowledgeService(
        session,
    ).get_document(
        document_id,
        tenant_id=auth_context.tenant.id,
    )

    return KnowledgeDocumentRead.model_validate(document)


@router.patch(
    "/documents/{document_id}",
    response_model=KnowledgeDocumentRead,
)
async def update_document(
    document_id: uuid.UUID,
    payload: KnowledgeDocumentUpdate,
    session: DatabaseSession,
    auth_context: TenantAdministratorContext,
) -> KnowledgeDocumentRead:
    document = await KnowledgeService(
        session,
    ).update_document(
        document_id=document_id,
        payload=payload,
        tenant_id=auth_context.tenant.id,
    )

    return KnowledgeDocumentRead.model_validate(document)


@router.post(
    "/documents/{document_id}/ingest",
    response_model=KnowledgeIngestionResponse,
)
async def ingest_document(
    document_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantAdministratorContext,
) -> KnowledgeIngestionResponse:
    document, chunk_count = await KnowledgeService(
        session,
    ).ingest_document(
        document_id,
        tenant_id=auth_context.tenant.id,
    )

    return KnowledgeIngestionResponse(
        document=KnowledgeDocumentRead.model_validate(
            document,
        ),
        chunks_created=chunk_count,
    )


@router.post(
    "/documents/{document_id}/activate",
    response_model=KnowledgeDocumentRead,
)
async def activate_document(
    document_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantAdministratorContext,
) -> KnowledgeDocumentRead:
    document = await KnowledgeService(
        session,
    ).activate_document(
        document_id=document_id,
        activated_by_id=auth_context.user.id,
        tenant_id=auth_context.tenant.id,
    )

    return KnowledgeDocumentRead.model_validate(document)


@router.post(
    "/documents/{document_id}/archive",
    response_model=KnowledgeDocumentRead,
)
async def archive_document(
    document_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantAdministratorContext,
) -> KnowledgeDocumentRead:
    document = await KnowledgeService(
        session,
    ).archive_document(
        document_id,
        tenant_id=auth_context.tenant.id,
    )

    return KnowledgeDocumentRead.model_validate(document)


@router.get(
    "/search",
    response_model=list[KnowledgeSearchResult],
)
async def search_knowledge(
    session: DatabaseSession,
    auth_context: TenantStaffContext,
    q: str = Query(
        min_length=2,
        max_length=500,
    ),
    limit: int = Query(
        default=10,
        ge=1,
        le=50,
    ),
) -> list[KnowledgeSearchResult]:
    return await KnowledgeService(session).search(
        query=q,
        limit=limit,
        tenant_id=auth_context.tenant.id,
    )


@router.post(
    "/embeddings/backfill",
    response_model=EmbeddingBackfillResponse,
)
async def backfill_embeddings(
    session: DatabaseSession,
    auth_context: TenantAdministratorContext,
    batch_size: int = Query(
        default=100,
        ge=1,
        le=1000,
    ),
) -> EmbeddingBackfillResponse:
    count = await EmbeddingBackfillService(
        session,
    ).backfill(
        batch_size=batch_size,
        tenant_id=auth_context.tenant.id,
    )

    return EmbeddingBackfillResponse(
        chunks_embedded=count,
    )
