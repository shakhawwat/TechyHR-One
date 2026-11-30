import uuid
from datetime import datetime, timezone

from sqlalchemy import distinct, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    BusinessRuleError,
    ResourceConflictError,
    ResourceNotFoundError,
)
from app.models.knowledge_chunk import KnowledgeChunk
from app.models.knowledge_document import (
    KnowledgeDocument,
    KnowledgeDocumentStatus,
    KnowledgeDocumentType,
)
from app.repositories.knowledge_chunk import (
    KnowledgeChunkRepository,
)
from app.repositories.knowledge_document import (
    KnowledgeDocumentRepository,
)
from app.schemas.knowledge import (
    KnowledgeDocumentCreate,
    KnowledgeDocumentUpdate,
    KnowledgeReadinessRead,
    KnowledgeSearchResult,
)
from app.services.embedding import get_embedding_provider
from app.services.knowledge_chunking import (
    chunk_document,
    normalize_content,
    sha256_text,
)


class KnowledgeService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.document_repository = (
            KnowledgeDocumentRepository(session)
        )
        self.chunk_repository = KnowledgeChunkRepository(
            session,
        )
        self.embedding_provider = get_embedding_provider()

    async def get_readiness(
        self,
        *,
        tenant_id: uuid.UUID,
    ) -> KnowledgeReadinessRead:
        active_documents = int(
            (
                await self.session.execute(
                    select(func.count(KnowledgeDocument.id)).where(
                        KnowledgeDocument.tenant_id == tenant_id,
                        KnowledgeDocument.status
                        == KnowledgeDocumentStatus.ACTIVE,
                    )
                )
            ).scalar_one()
        )

        usable_conditions = (
            KnowledgeDocument.tenant_id == tenant_id,
            KnowledgeDocument.status
            == KnowledgeDocumentStatus.ACTIVE,
            func.length(
                func.trim(KnowledgeChunk.content)
            )
            > 0,
        )

        readiness_counts = (
            await self.session.execute(
                select(
                    func.count(
                        distinct(KnowledgeDocument.id)
                    ),
                    func.count(KnowledgeChunk.id),
                    func.count(KnowledgeChunk.embedding),
                )
                .join(
                    KnowledgeDocument,
                    KnowledgeDocument.id
                    == KnowledgeChunk.document_id,
                )
                .where(*usable_conditions)
            )
        ).one()

        usable_documents = int(
            readiness_counts[0] or 0
        )
        usable_chunks = int(
            readiness_counts[1] or 0
        )
        embedded_chunks = int(
            readiness_counts[2] or 0
        )

        if active_documents == 0:
            reason = "no_active_documents"
        elif usable_chunks == 0:
            reason = "no_usable_chunks"
        else:
            reason = "ready"

        return KnowledgeReadinessRead(
            ready=usable_chunks > 0,
            active_documents=active_documents,
            usable_documents=usable_documents,
            usable_chunks=usable_chunks,
            embedded_chunks=embedded_chunks,
            reason=reason,
        )

    async def create_document(
        self,
        *,
        payload: KnowledgeDocumentCreate,
        created_by_id: uuid.UUID,
        tenant_id: uuid.UUID,
    ) -> KnowledgeDocument:
        normalized_content = normalize_content(
            payload.original_content,
        )
        content_hash = sha256_text(
            normalized_content,
        )

        duplicate = await self.document_repository.get_by_hash(
            content_hash,
            tenant_id=tenant_id,
        )

        if duplicate is not None:
            raise ResourceConflictError(
                "A knowledge document with identical content "
                "already exists.",
            )

        version = await self.document_repository.next_version(
            payload.slug,
            tenant_id=tenant_id,
        )

        document = await self.document_repository.create(
            title=payload.title,
            slug=payload.slug,
            description=payload.description,
            document_type=payload.document_type,
            version=version,
            source_name=payload.source_name,
            source_uri=payload.source_uri,
            mime_type=payload.mime_type,
            original_content=normalized_content,
            content_hash=content_hash,
            language=payload.language.lower(),
            tags=sorted(
                {
                    tag.strip().lower()
                    for tag in payload.tags
                    if tag.strip()
                }
            ),
            document_metadata=payload.document_metadata,
            created_by_id=created_by_id,
            tenant_id=tenant_id,
        )

        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()

            raise ResourceConflictError(
                "Knowledge document conflicts with existing data.",
            ) from exc

        created_document = (
            await self.document_repository.get_by_id(
                document.id,
                tenant_id=tenant_id,
            )
        )

        if created_document is None:
            raise ResourceNotFoundError(
                "Knowledge document not found.",
            )

        return created_document

    async def get_document(
        self,
        document_id: uuid.UUID,
        *,
        tenant_id: uuid.UUID | None = None,
    ) -> KnowledgeDocument:
        document = await self.document_repository.get_by_id(
            document_id,
            tenant_id=tenant_id,
        )

        if document is None:
            raise ResourceNotFoundError(
                "Knowledge document not found.",
            )

        return document

    async def list_documents(
        self,
        *,
        status: KnowledgeDocumentStatus | None,
        document_type: KnowledgeDocumentType | None,
        tenant_id: uuid.UUID,
    ) -> list[KnowledgeDocument]:
        return await self.document_repository.list_documents(
            status=status,
            document_type=document_type,
            tenant_id=tenant_id,
        )

    async def update_document(
        self,
        *,
        document_id: uuid.UUID,
        payload: KnowledgeDocumentUpdate,
        tenant_id: uuid.UUID,
    ) -> KnowledgeDocument:
        document = await self.get_document(document_id, tenant_id=tenant_id)

        if document.status == KnowledgeDocumentStatus.ACTIVE:
            raise BusinessRuleError(
                "Active knowledge documents cannot be edited. "
                "Create a new version instead.",
            )

        if document.status == KnowledgeDocumentStatus.ARCHIVED:
            raise BusinessRuleError(
                "Archived knowledge documents cannot be edited.",
            )

        fields = payload.model_fields_set

        if "title" in fields:
            document.title = payload.title

        if "description" in fields:
            document.description = payload.description

        if "document_type" in fields:
            document.document_type = payload.document_type

        if "source_name" in fields:
            document.source_name = payload.source_name

        if "source_uri" in fields:
            document.source_uri = payload.source_uri

        if "mime_type" in fields:
            document.mime_type = payload.mime_type

        if "language" in fields and payload.language is not None:
            document.language = payload.language.lower()

        if "tags" in fields and payload.tags is not None:
            document.tags = sorted(
                {
                    tag.strip().lower()
                    for tag in payload.tags
                    if tag.strip()
                }
            )

        if (
            "document_metadata" in fields
            and payload.document_metadata is not None
        ):
            document.document_metadata = (
                payload.document_metadata
            )

        if (
            "original_content" in fields
            and payload.original_content is not None
        ):
            normalized_content = normalize_content(
                payload.original_content,
            )
            new_hash = sha256_text(
                normalized_content,
            )

            duplicate = (
                await self.document_repository.get_by_hash(
                    new_hash,
                    tenant_id=tenant_id,
                )
            )

            if (
                duplicate is not None
                and duplicate.id != document.id
            ):
                raise ResourceConflictError(
                    "A knowledge document with identical content "
                    "already exists.",
                )

            document.original_content = normalized_content
            document.content_hash = new_hash
            document.status = KnowledgeDocumentStatus.DRAFT
            document.processing_error = None

            await self.chunk_repository.delete_by_document(
                document.id,
                tenant_id=tenant_id,
            )

        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()

            raise ResourceConflictError(
                "Knowledge document update conflicts with "
                "existing data.",
            ) from exc

        updated_document = (
            await self.document_repository.get_by_id(
                document.id,
                tenant_id=tenant_id,
            )
        )

        if updated_document is None:
            raise ResourceNotFoundError(
                "Knowledge document not found.",
            )

        return updated_document

    async def ingest_document(
        self,
        document_id: uuid.UUID,
        *,
        tenant_id: uuid.UUID,
    ) -> tuple[KnowledgeDocument, int]:
        document = await self.get_document(document_id, tenant_id=tenant_id)

        if document.status == KnowledgeDocumentStatus.ARCHIVED:
            raise BusinessRuleError(
                "Archived documents cannot be ingested.",
            )

        chunks = chunk_document(
            document.original_content,
        )

        if not chunks:
            raise BusinessRuleError(
                "The document did not produce any searchable chunks.",
            )

        document.status = KnowledgeDocumentStatus.PROCESSING
        document.processing_error = None

        try:
            await self.chunk_repository.delete_by_document(
                document.id,
                tenant_id=tenant_id,
            )

            await self.chunk_repository.create_many(
                document_id=document.id,
                chunks=chunks,
                embedding_provider=self.embedding_provider,
            )

            document.status = KnowledgeDocumentStatus.DRAFT

            await self.session.commit()
        except Exception as exc:
            await self.session.rollback()

            failed_document = (
                await self.document_repository.get_by_id(
                    document_id,
                    tenant_id=tenant_id,
                )
            )

            if failed_document is not None:
                failed_document.status = (
                    KnowledgeDocumentStatus.FAILED
                )
                failed_document.processing_error = str(exc)
                await self.session.commit()

            raise

        ingested_document = (
            await self.document_repository.get_by_id(
                document.id,
                tenant_id=tenant_id,
            )
        )

        if ingested_document is None:
            raise ResourceNotFoundError(
                "Knowledge document not found.",
            )

        return ingested_document, len(chunks)

    async def activate_document(
        self,
        *,
        document_id: uuid.UUID,
        activated_by_id: uuid.UUID,
        tenant_id: uuid.UUID,
    ) -> KnowledgeDocument:
        document = await self.get_document(document_id, tenant_id=tenant_id)

        if document.status == KnowledgeDocumentStatus.ARCHIVED:
            raise BusinessRuleError(
                "Archived documents cannot be activated.",
            )

        if not document.chunks:
            raise BusinessRuleError(
                "The document must be ingested before activation.",
            )

        active_versions = (
            await self.document_repository.list_documents(
                status=KnowledgeDocumentStatus.ACTIVE,
                document_type=None,
                tenant_id=tenant_id,
            )
        )

        now = datetime.now(timezone.utc)

        for existing in active_versions:
            if (
                existing.slug == document.slug
                and existing.id != document.id
            ):
                await self.document_repository.archive(
                    existing,
                    archived_at=now,
                )

        await self.document_repository.activate(
            document,
            activated_by_id=activated_by_id,
            activated_at=now,
        )

        await self.session.commit()

        activated_document = (
            await self.document_repository.get_by_id(
                document.id,
                tenant_id=tenant_id,
            )
        )

        if activated_document is None:
            raise ResourceNotFoundError(
                "Knowledge document not found.",
            )

        return activated_document

    async def archive_document(
        self,
        document_id: uuid.UUID,
        *,
        tenant_id: uuid.UUID,
    ) -> KnowledgeDocument:
        document = await self.get_document(document_id, tenant_id=tenant_id)

        if document.status == KnowledgeDocumentStatus.ARCHIVED:
            raise BusinessRuleError(
                "The document is already archived.",
            )

        await self.document_repository.archive(
            document,
            archived_at=datetime.now(timezone.utc),
        )

        await self.session.commit()

        archived_document = (
            await self.document_repository.get_by_id(
                document.id,
                tenant_id=tenant_id,
            )
        )

        if archived_document is None:
            raise ResourceNotFoundError(
                "Knowledge document not found.",
            )

        return archived_document

    async def search(
        self,
        *,
        query: str,
        limit: int,
        tenant_id: uuid.UUID,
    ) -> list[KnowledgeSearchResult]:
        normalized_query = query.strip()

        if len(normalized_query) < 2:
            raise BusinessRuleError(
                "Knowledge search queries must contain at least "
                "two characters.",
            )

        query_embedding = (
            await self.embedding_provider.embed_text(
                normalized_query,
            )
        )

        matches = await self.chunk_repository.hybrid_search(
            query=normalized_query,
            query_embedding=query_embedding,
            limit=limit,
            tenant_id=tenant_id,
            candidate_limit=max(
                20,
                limit * 4,
            ),
        )

        return [
            KnowledgeSearchResult(
                chunk_id=chunk.id,
                document_id=document.id,
                document_title=document.title,
                document_slug=document.slug,
                document_type=document.document_type,
                document_version=document.version,
                heading=chunk.heading,
                content=chunk.content,
                chunk_index=chunk.chunk_index,
                score=round(
                    hybrid_score,
                    6,
                ),
                lexical_score=round(
                    lexical_score,
                    6,
                ),
                vector_score=round(
                    vector_score,
                    6,
                ),
            )
            for (
                chunk,
                document,
                hybrid_score,
                lexical_score,
                vector_score,
            ) in matches
        ]
