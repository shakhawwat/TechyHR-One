import uuid
from datetime import datetime, timezone

from sqlalchemy import case, delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.knowledge_chunk import KnowledgeChunk
from app.models.knowledge_document import (
    KnowledgeDocument,
    KnowledgeDocumentStatus,
    KnowledgeDocumentType,
)
from app.services.embedding import EmbeddingProvider
from app.services.knowledge_chunking import ChunkPayload


class KnowledgeChunkRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def delete_by_document(
        self,
        document_id: uuid.UUID,
        *,
        tenant_id: uuid.UUID | None = None,
    ) -> None:
        statement = delete(KnowledgeChunk).where(
            KnowledgeChunk.document_id == document_id,
        )
        if tenant_id is not None:
            statement = statement.where(
                KnowledgeChunk.document_id.in_(
                    select(KnowledgeDocument.id).where(
                        KnowledgeDocument.id == document_id,
                        KnowledgeDocument.tenant_id == tenant_id,
                    )
                )
            )

        await self.session.execute(statement)

    async def create_many(
        self,
        *,
        document_id: uuid.UUID,
        chunks: list[ChunkPayload],
        embedding_provider: EmbeddingProvider,
    ) -> list[KnowledgeChunk]:
        embeddings = await embedding_provider.embed_many(
            [chunk.content for chunk in chunks]
        )

        embedded_at = datetime.now(timezone.utc)

        rows = [
            KnowledgeChunk(
                document_id=document_id,
                chunk_index=chunk.chunk_index,
                heading=chunk.heading,
                content=chunk.content,
                token_count=chunk.token_count,
                character_count=chunk.character_count,
                content_hash=chunk.content_hash,
                embedding=embedding,
                embedding_model=embedding_provider.model_name,
                embedded_at=embedded_at,
                chunk_metadata={},
            )
            for chunk, embedding in zip(
                chunks,
                embeddings,
                strict=True,
            )
        ]

        self.session.add_all(rows)
        await self.session.flush()

        return rows

    async def vector_search(
        self,
        *,
        query_embedding: list[float],
        limit: int,
        tenant_id: uuid.UUID,
        document_types: set[KnowledgeDocumentType] | None = None,
    ) -> list[
        tuple[
            KnowledgeChunk,
            KnowledgeDocument,
            float,
        ]
    ]:
        cosine_distance = (
            KnowledgeChunk.embedding.cosine_distance(
                query_embedding,
            )
        )

        similarity = (
            1.0 - cosine_distance
        ).label("vector_score")

        conditions = [
            KnowledgeDocument.tenant_id == tenant_id,
            KnowledgeDocument.status
            == KnowledgeDocumentStatus.ACTIVE,
            KnowledgeChunk.embedding.is_not(None),
        ]

        if document_types:
            conditions.append(
                KnowledgeDocument.document_type.in_(
                    document_types,
                )
            )

        statement = (
            select(
                KnowledgeChunk,
                KnowledgeDocument,
                similarity,
            )
            .join(
                KnowledgeDocument,
                KnowledgeDocument.id
                == KnowledgeChunk.document_id,
            )
            .where(*conditions)
            .order_by(
                cosine_distance.asc(),
                KnowledgeChunk.chunk_index.asc(),
            )
            .limit(limit)
        )

        result = await self.session.execute(statement)

        matches: list[
            tuple[
                KnowledgeChunk,
                KnowledgeDocument,
                float,
            ]
        ] = []

        for row in result.all():
            vector_score = max(
                0.0,
                min(
                    1.0,
                    float(row[2] or 0.0),
                ),
            )

            if (
                vector_score
                < settings.knowledge_min_vector_score
            ):
                continue

            matches.append(
                (
                    row[0],
                    row[1],
                    vector_score,
                )
            )

        return matches

    async def hybrid_search(
        self,
        *,
        query: str,
        query_embedding: list[float],
        limit: int,
        tenant_id: uuid.UUID,
        candidate_limit: int = 20,
        document_types: set[KnowledgeDocumentType] | None = None,
    ) -> list[
        tuple[
            KnowledgeChunk,
            KnowledgeDocument,
            float,
            float,
            float,
        ]
    ]:
        lexical_results = await self.search(
            query=query,
            limit=candidate_limit,
            tenant_id=tenant_id,
            document_types=document_types,
        )

        vector_results = await self.vector_search(
            query_embedding=query_embedding,
            limit=candidate_limit,
            tenant_id=tenant_id,
            document_types=document_types,
        )

        candidates: dict[
            str,
            dict[str, object],
        ] = {}

        for chunk, document, lexical_score in lexical_results:
            key = str(chunk.id)

            candidates[key] = {
                "chunk": chunk,
                "document": document,
                "lexical_score": min(
                    1.0,
                    float(lexical_score) / 2.0,
                ),
                "vector_score": 0.0,
            }

        for chunk, document, vector_score in vector_results:
            key = str(chunk.id)

            if key not in candidates:
                candidates[key] = {
                    "chunk": chunk,
                    "document": document,
                    "lexical_score": 0.0,
                    "vector_score": vector_score,
                }
            else:
                candidates[key]["vector_score"] = (
                    vector_score
                )

        ranked: list[
            tuple[
                KnowledgeChunk,
                KnowledgeDocument,
                float,
                float,
                float,
            ]
        ] = []

        for candidate in candidates.values():
            lexical_score = float(
                candidate["lexical_score"]
            )
            vector_score = float(
                candidate["vector_score"]
            )

            hybrid_score = (
                settings.knowledge_lexical_weight
                * lexical_score
                + settings.knowledge_vector_weight
                * vector_score
            )

            ranked.append(
                (
                    candidate["chunk"],
                    candidate["document"],
                    hybrid_score,
                    lexical_score,
                    vector_score,
                )
            )

        ranked.sort(
            key=lambda row: (
                -row[2],
                -(
                    row[1].activated_at.timestamp()
                    if row[1].activated_at is not None
                    else 0.0
                ),
                row[1].title,
                row[0].chunk_index,
            )
        )

        relevant_results = [
            row
            for row in ranked
            if (
                row[2]
                >= settings.knowledge_min_hybrid_score
            )
        ]

        return relevant_results[:limit]

    async def search(
        self,
        *,
        query: str,
        limit: int,
        tenant_id: uuid.UUID,
        document_types: set[str] | None = None,
    ) -> list[
        tuple[
            KnowledgeChunk,
            KnowledgeDocument,
            float,
        ]
    ]:
        normalized_query = query.strip()

        if not normalized_query:
            return []

        pattern = f"%{normalized_query}%"
        terms = [
            term
            for term in dict.fromkeys(normalized_query.split())
            if len(term) >= 3
        ]
        term_patterns = [
            f"%{term}%"
            for term in terms
        ]
        match_conditions = [
            KnowledgeChunk.content.ilike(pattern),
            func.coalesce(
                KnowledgeChunk.heading,
                "",
            ).ilike(pattern),
        ]

        for term_pattern in term_patterns:
            match_conditions.extend(
                [
                    KnowledgeChunk.content.ilike(
                        term_pattern
                    ),
                    func.coalesce(
                        KnowledgeChunk.heading,
                        "",
                    ).ilike(term_pattern),
                ]
            )

        score = (
            case(
                (
                    KnowledgeChunk.content.ilike(pattern),
                    4.0,
                ),
                else_=0.0,
            )
            + case(
                (
                    func.coalesce(
                        KnowledgeChunk.heading,
                        "",
                    ).ilike(pattern),
                    2.0,
                ),
                else_=0.0,
            )
        )

        for term_pattern in term_patterns:
            score = score + case(
                (
                    KnowledgeChunk.content.ilike(term_pattern),
                    1.0,
                ),
                else_=0.0,
            ) + case(
                (
                    func.coalesce(
                        KnowledgeChunk.heading,
                        "",
                    ).ilike(term_pattern),
                    0.5,
                ),
                else_=0.0,
            )

        score = score.label("score")

        fallback_score = case(
            (
                KnowledgeChunk.content.ilike(pattern),
                2.0,
            ),
            else_=1.0,
        ).label("fallback_score")

        conditions = [
            KnowledgeDocument.tenant_id == tenant_id,
            KnowledgeDocument.status
            == KnowledgeDocumentStatus.ACTIVE,
            or_(*match_conditions),
        ]

        if document_types:
            conditions.append(
                KnowledgeDocument.document_type.in_(
                    document_types,
                )
            )

        statement = (
            select(
                KnowledgeChunk,
                KnowledgeDocument,
                score,
                fallback_score,
            )
            .join(
                KnowledgeDocument,
                KnowledgeDocument.id
                == KnowledgeChunk.document_id,
            )
            .where(*conditions)
            .order_by(
                score.desc(),
                fallback_score.desc(),
                KnowledgeDocument.activated_at.desc(),
                KnowledgeChunk.chunk_index.asc(),
            )
            .limit(limit)
        )

        result = await self.session.execute(statement)

        return [
            (
                row[0],
                row[1],
                float(row[2]),
            )
            for row in result.all()
        ]
