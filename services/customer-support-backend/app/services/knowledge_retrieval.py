import re
import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.knowledge_document import (
    KnowledgeDocumentType,
)
from app.repositories.knowledge_chunk import (
    KnowledgeChunkRepository,
)
from app.services.embedding import (
    EmbeddingProvider,
    get_embedding_provider,
)


INTENT_QUERY_TERMS: dict[str, list[str]] = {
    "refund_request": [
        "refund eligibility",
        "refund payment method",
        "return policy",
    ],
    "return_replacement_request": [
        "return policy",
        "replacement policy",
        "damaged item return",
        "defective item replacement",
        "return window",
    ],
    "cancellation_request": [
        "cancel order before fulfillment",
        "order cancellation policy",
    ],
    "payment_issue": [
        "payment billing charged card",
        "payment verification policy",
        "duplicate charge refund delay",
        "unauthorized charge incorrect amount",
        "payment pending declined payment",
        "charged after cancellation",
        "billing dispute chargeback guidance",
    ],
    "shipping_issue": [
        "shipping delivery tracking package delay",
        "carrier tracking guidance",
    ],
    "technical_issue": [
        "technical login password access error",
        "account troubleshooting",
    ],
    "complaint": [
        "customer complaint escalation",
        "customer concern resolution",
    ],
    "product_question": [
        "product feature compatibility",
    ],
    "order_issue": [
        "order fulfillment purchase issue",
    ],
    "general_support": [
        "customer support guidance",
    ],
}


INTENT_DOCUMENT_TYPES: dict[
    str,
    set[KnowledgeDocumentType],
] = {
    "refund_request": {
        KnowledgeDocumentType.REFUND,
        KnowledgeDocumentType.PAYMENT,
        KnowledgeDocumentType.FAQ,
        KnowledgeDocumentType.INTERNAL_PROCEDURE,
    },
    "return_replacement_request": {
        KnowledgeDocumentType.REFUND,
        KnowledgeDocumentType.SHIPPING,
        KnowledgeDocumentType.PRODUCT_GUIDE,
        KnowledgeDocumentType.FAQ,
        KnowledgeDocumentType.INTERNAL_PROCEDURE,
    },
    "cancellation_request": {
        KnowledgeDocumentType.CANCELLATION,
        KnowledgeDocumentType.FAQ,
        KnowledgeDocumentType.INTERNAL_PROCEDURE,
    },
    "payment_issue": {
        KnowledgeDocumentType.PAYMENT,
        KnowledgeDocumentType.REFUND,
        KnowledgeDocumentType.FAQ,
        KnowledgeDocumentType.TROUBLESHOOTING,
        KnowledgeDocumentType.OTHER,
    },
    "shipping_issue": {
        KnowledgeDocumentType.SHIPPING,
        KnowledgeDocumentType.FAQ,
        KnowledgeDocumentType.TROUBLESHOOTING,
        KnowledgeDocumentType.INTERNAL_PROCEDURE,
    },
    "technical_issue": {
        KnowledgeDocumentType.TROUBLESHOOTING,
        KnowledgeDocumentType.PRODUCT_GUIDE,
        KnowledgeDocumentType.FAQ,
        KnowledgeDocumentType.INTERNAL_PROCEDURE,
    },
    "complaint": {
        KnowledgeDocumentType.INTERNAL_PROCEDURE,
        KnowledgeDocumentType.FAQ,
        KnowledgeDocumentType.OTHER,
    },
    "product_question": {
        KnowledgeDocumentType.PRODUCT_GUIDE,
        KnowledgeDocumentType.FAQ,
        KnowledgeDocumentType.OTHER,
    },
    "order_issue": {
        KnowledgeDocumentType.SHIPPING,
        KnowledgeDocumentType.PAYMENT,
        KnowledgeDocumentType.CANCELLATION,
        KnowledgeDocumentType.FAQ,
        KnowledgeDocumentType.INTERNAL_PROCEDURE,
    },
    "general_support": {
        KnowledgeDocumentType.FAQ,
        KnowledgeDocumentType.INTERNAL_PROCEDURE,
        KnowledgeDocumentType.OTHER,
    },
}


STOPWORDS = {
    "about",
    "after",
    "again",
    "been",
    "before",
    "could",
    "customer",
    "days",
    "from",
    "have",
    "into",
    "just",
    "need",
    "order",
    "please",
    "that",
    "their",
    "there",
    "these",
    "they",
    "this",
    "want",
    "what",
    "when",
    "where",
    "which",
    "with",
    "would",
    "your",
}


class KnowledgeRetrievalService:
    def __init__(self, session: AsyncSession) -> None:
        self.chunk_repository = KnowledgeChunkRepository(
            session,
        )
        self.embedding_provider: EmbeddingProvider = (
            get_embedding_provider()
        )

    @staticmethod
    def extract_keywords(
        value: str,
    ) -> list[str]:
        words = re.findall(
            r"[a-zA-Z0-9][a-zA-Z0-9_-]+",
            value.lower(),
        )

        return [
            word
            for word in words
            if len(word) >= 4
            and word not in STOPWORDS
        ]

    def build_query_terms(
        self,
        *,
        intent: str,
        ticket_subject: str,
        ticket_summary: str | None,
        triggering_message: str,
    ) -> list[str]:
        terms: list[str] = []

        terms.extend(
            INTENT_QUERY_TERMS.get(
                intent,
                INTENT_QUERY_TERMS["general_support"],
            )
        )

        free_text = " ".join(
            [
                ticket_subject,
                ticket_summary or "",
                triggering_message,
            ]
        )

        terms.extend(
            self.extract_keywords(free_text)
        )

        unique_terms: list[str] = []
        seen: set[str] = set()

        for term in terms:
            normalized = term.strip().lower()

            if (
                len(normalized) < 2
                or normalized in seen
            ):
                continue

            seen.add(normalized)
            unique_terms.append(normalized)

        return unique_terms[:12]

    def build_semantic_query(
        self,
        *,
        intent: str,
        ticket_subject: str,
        ticket_summary: str | None,
        triggering_message: str,
    ) -> str:
        intent_terms = INTENT_QUERY_TERMS.get(
            intent,
            INTENT_QUERY_TERMS["general_support"],
        )

        parts = [
            *intent_terms,
            ticket_subject,
            ticket_summary or "",
            triggering_message,
        ]

        return " ".join(
            part.strip()
            for part in parts
            if part.strip()
        )

    async def retrieve(
        self,
        *,
        intent: str,
        ticket_subject: str,
        ticket_summary: str | None,
        triggering_message: str,
        tenant_id: uuid.UUID,
        limit: int = 3,
    ) -> tuple[list[str], list[dict[str, Any]]]:
        query_terms = self.build_query_terms(
            intent=intent,
            ticket_subject=ticket_subject,
            ticket_summary=ticket_summary,
            triggering_message=triggering_message,
        )

        semantic_query = self.build_semantic_query(
            intent=intent,
            ticket_subject=ticket_subject,
            ticket_summary=ticket_summary,
            triggering_message=triggering_message,
        )

        query_embedding = (
            await self.embedding_provider.embed_text(
                semantic_query,
            )
        )

        lexical_query = " ".join(
            query_terms
        )

        allowed_document_types = (
            INTENT_DOCUMENT_TYPES.get(
                intent,
                INTENT_DOCUMENT_TYPES[
                    "general_support"
                ],
            )
        )

        matches = await self.chunk_repository.hybrid_search(
            query=lexical_query,
            query_embedding=query_embedding,
            limit=limit,
            tenant_id=tenant_id,
            candidate_limit=20,
            document_types=allowed_document_types,
        )

        context = [
            {
                "chunk_id": str(chunk.id),
                "document_id": str(document.id),
                "document_title": document.title,
                "document_slug": document.slug,
                "document_type": (
                    document.document_type.value
                ),
                "document_version": document.version,
                "heading": chunk.heading,
                "content": chunk.content,
                "chunk_index": chunk.chunk_index,
                "matched_terms": query_terms,
                "score": round(
                    hybrid_score,
                    6,
                ),
                "lexical_score": round(
                    lexical_score,
                    6,
                ),
                "vector_score": round(
                    vector_score,
                    6,
                ),
                "embedding_model": (
                    chunk.embedding_model
                ),
            }
            for (
                chunk,
                document,
                hybrid_score,
                lexical_score,
                vector_score,
            ) in matches
        ]

        return query_terms, context
