from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.knowledge_document import (
    KnowledgeDocumentStatus,
    KnowledgeDocumentType,
)
from app.schemas.common import EntitySchema


class KnowledgeDocumentCreate(BaseModel):
    title: str = Field(
        min_length=3,
        max_length=255,
    )
    slug: str = Field(
        min_length=3,
        max_length=255,
        pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$",
    )
    description: str | None = None
    document_type: KnowledgeDocumentType = (
        KnowledgeDocumentType.OTHER
    )
    source_name: str | None = Field(
        default=None,
        max_length=255,
    )
    source_uri: str | None = None
    mime_type: str | None = Field(
        default="text/plain",
        max_length=150,
    )
    original_content: str = Field(
        min_length=10,
    )
    language: str = Field(
        default="en",
        min_length=2,
        max_length=20,
    )
    tags: list[str] = Field(default_factory=list)
    document_metadata: dict[str, Any] = Field(
        default_factory=dict,
    )


class KnowledgeDocumentUpdate(BaseModel):
    title: str | None = Field(
        default=None,
        min_length=3,
        max_length=255,
    )
    description: str | None = None
    document_type: KnowledgeDocumentType | None = None
    source_name: str | None = Field(
        default=None,
        max_length=255,
    )
    source_uri: str | None = None
    mime_type: str | None = Field(
        default=None,
        max_length=150,
    )
    original_content: str | None = Field(
        default=None,
        min_length=10,
    )
    language: str | None = Field(
        default=None,
        min_length=2,
        max_length=20,
    )
    tags: list[str] | None = None
    document_metadata: dict[str, Any] | None = None


class KnowledgeChunkRead(EntitySchema):
    document_id: UUID
    chunk_index: int
    heading: str | None
    content: str
    token_count: int | None
    character_count: int
    content_hash: str
    chunk_metadata: dict[str, Any]


class KnowledgeDocumentRead(EntitySchema):
    title: str
    slug: str
    description: str | None
    document_type: KnowledgeDocumentType
    status: KnowledgeDocumentStatus
    version: int
    source_name: str | None
    source_uri: str | None
    mime_type: str | None
    original_content: str
    content_hash: str
    language: str
    tags: list[str]
    document_metadata: dict[str, Any]
    created_by_id: UUID | None
    activated_by_id: UUID | None
    activated_at: datetime | None
    archived_at: datetime | None
    processing_error: str | None
    chunks: list[KnowledgeChunkRead] = Field(
        default_factory=list,
    )


class KnowledgeIngestionResponse(BaseModel):
    document: KnowledgeDocumentRead
    chunks_created: int


class KnowledgeReadinessRead(BaseModel):
    ready: bool
    active_documents: int
    usable_documents: int
    usable_chunks: int
    embedded_chunks: int
    reason: str


class KnowledgeSearchResult(BaseModel):
    chunk_id: UUID
    document_id: UUID
    document_title: str
    document_slug: str
    document_type: KnowledgeDocumentType
    document_version: int
    heading: str | None
    content: str
    chunk_index: int
    score: float
    lexical_score: float = 0.0
    vector_score: float = 0.0


class EmbeddingBackfillResponse(BaseModel):
    chunks_embedded: int
