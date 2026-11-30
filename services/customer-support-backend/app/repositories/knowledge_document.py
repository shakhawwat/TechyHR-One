import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.knowledge_document import (
    KnowledgeDocument,
    KnowledgeDocumentStatus,
    KnowledgeDocumentType,
)


class KnowledgeDocumentRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_id(
        self,
        document_id: uuid.UUID,
        *,
        tenant_id: uuid.UUID | None = None,
    ) -> KnowledgeDocument | None:
        statement = (
            select(KnowledgeDocument)
            .options(
                selectinload(
                    KnowledgeDocument.chunks,
                )
            )
            .where(
                KnowledgeDocument.id == document_id,
            )
            .execution_options(
                populate_existing=True,
            )
        )
        if tenant_id is not None:
            statement = statement.where(KnowledgeDocument.tenant_id == tenant_id)

        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def list_documents(
        self,
        *,
        status: KnowledgeDocumentStatus | None = None,
        document_type: KnowledgeDocumentType | None = None,
        tenant_id: uuid.UUID | None = None,
    ) -> list[KnowledgeDocument]:
        statement = (
            select(KnowledgeDocument)
            .options(
                selectinload(
                    KnowledgeDocument.chunks,
                )
            )
            .order_by(
                KnowledgeDocument.created_at.desc(),
            )
        )

        if tenant_id is not None:
            statement = statement.where(KnowledgeDocument.tenant_id == tenant_id)

        if status is not None:
            statement = statement.where(
                KnowledgeDocument.status == status,
            )

        if document_type is not None:
            statement = statement.where(
                KnowledgeDocument.document_type
                == document_type,
            )

        result = await self.session.execute(statement)
        return list(result.scalars().unique().all())

    async def get_by_hash(
        self,
        content_hash: str,
        *,
        tenant_id: uuid.UUID | None = None,
    ) -> KnowledgeDocument | None:
        statement = (
            select(KnowledgeDocument)
            .where(KnowledgeDocument.content_hash == content_hash)
        )
        if tenant_id is not None:
            statement = statement.where(KnowledgeDocument.tenant_id == tenant_id)

        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def next_version(
        self,
        slug: str,
        *,
        tenant_id: uuid.UUID | None = None,
    ) -> int:
        statement = (
            select(func.max(KnowledgeDocument.version))
            .where(KnowledgeDocument.slug == slug)
        )
        if tenant_id is not None:
            statement = statement.where(KnowledgeDocument.tenant_id == tenant_id)

        result = await self.session.execute(statement)
        latest_version = result.scalar_one_or_none()

        return int(latest_version or 0) + 1

    async def create(
        self,
        *,
        title: str,
        slug: str,
        description: str | None,
        document_type: KnowledgeDocumentType,
        version: int,
        source_name: str | None,
        source_uri: str | None,
        mime_type: str | None,
        original_content: str,
        content_hash: str,
        language: str,
        tags: list[str],
        document_metadata: dict[str, Any],
        created_by_id: uuid.UUID,
        tenant_id: uuid.UUID,
    ) -> KnowledgeDocument:
        document = KnowledgeDocument(
            tenant_id=tenant_id,
            title=title,
            slug=slug,
            description=description,
            document_type=document_type,
            status=KnowledgeDocumentStatus.DRAFT,
            version=version,
            source_name=source_name,
            source_uri=source_uri,
            mime_type=mime_type,
            original_content=original_content,
            content_hash=content_hash,
            language=language,
            tags=tags,
            document_metadata=document_metadata,
            created_by_id=created_by_id,
        )

        self.session.add(document)
        await self.session.flush()
        await self.session.refresh(document)

        return document

    async def activate(
        self,
        document: KnowledgeDocument,
        *,
        activated_by_id: uuid.UUID,
        activated_at: datetime,
    ) -> KnowledgeDocument:
        document.status = KnowledgeDocumentStatus.ACTIVE
        document.activated_by_id = activated_by_id
        document.activated_at = activated_at
        document.archived_at = None
        document.processing_error = None

        await self.session.flush()
        return document

    async def archive(
        self,
        document: KnowledgeDocument,
        *,
        archived_at: datetime,
    ) -> KnowledgeDocument:
        document.status = KnowledgeDocumentStatus.ARCHIVED
        document.archived_at = archived_at

        await self.session.flush()
        return document
