from datetime import datetime, timezone

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.knowledge_chunk import KnowledgeChunk
from app.models.knowledge_document import KnowledgeDocument
from app.services.embedding import (
    EmbeddingProvider,
    get_embedding_provider,
)


class EmbeddingBackfillService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.embedding_provider: EmbeddingProvider = (
            get_embedding_provider()
        )

    async def count_pending(
        self,
        *,
        tenant_id=None,
    ) -> int:
        statement = select(KnowledgeChunk.id)
        if tenant_id is not None:
            statement = statement.join(
                KnowledgeDocument,
                KnowledgeDocument.id == KnowledgeChunk.document_id,
            ).where(KnowledgeDocument.tenant_id == tenant_id)
        statement = statement.where(
            or_(
                KnowledgeChunk.embedding.is_(None),
                KnowledgeChunk.embedding_model.is_(None),
                KnowledgeChunk.embedding_model
                != self.embedding_provider.model_name,
            )
        )

        result = await self.session.execute(statement)
        return len(result.scalars().all())

    async def backfill(
        self,
        *,
        batch_size: int = 100,
        tenant_id=None,
    ) -> int:
        statement = select(KnowledgeChunk)
        if tenant_id is not None:
            statement = statement.join(
                KnowledgeDocument,
                KnowledgeDocument.id == KnowledgeChunk.document_id,
            ).where(KnowledgeDocument.tenant_id == tenant_id)
        statement = (
            statement.where(
            or_(
                KnowledgeChunk.embedding.is_(None),
                KnowledgeChunk.embedding_model.is_(None),
                KnowledgeChunk.embedding_model
                != self.embedding_provider.model_name,
            )
        )
            .order_by(
                KnowledgeChunk.created_at.asc(),
            )
            .limit(batch_size)
        )

        result = await self.session.execute(statement)
        chunks = list(result.scalars().all())

        if not chunks:
            return 0

        embeddings = (
            await self.embedding_provider.embed_many(
                [chunk.content for chunk in chunks]
            )
        )

        embedded_at = datetime.now(timezone.utc)

        for chunk, embedding in zip(
            chunks,
            embeddings,
            strict=True,
        ):
            chunk.embedding = embedding
            chunk.embedding_model = (
                self.embedding_provider.model_name
            )
            chunk.embedded_at = embedded_at

        await self.session.commit()

        return len(chunks)
