# 12 — Knowledge & Memory

## Scope
Stores tenant knowledge documents/chunks and persistent support memory/summaries with evidence references. This domain supplies grounded context to AI and staff workflows.

**Actors:** administrator for knowledge administration; staff/AI workflows for retrieval; memory generation is system-driven.

## Frontend ↔ Backend map

| Layer | Implementation |
|---|---|
| Frontend | `/dashboard/knowledge`, ticket workspace memory/context surfaces |
| APIs | knowledge document endpoints; `/memory/tickets/{ticket_id}/context` |
| Services | knowledge ingestion/retrieval and memory/summary services |
| Vector persistence | `knowledge_chunks.embedding` uses pgvector `Vector(384)` |
| Tenant boundary | `knowledge_documents.tenant_id`; downstream ticket/customer ownership constrains memory reads |

```mermaid
flowchart LR
    UI[Knowledge Admin / Ticket Context UI]
    API[Knowledge + Memory APIs]
    SVC[Knowledge / Memory Services]
    KD[(knowledge_documents)]
    KC[(knowledge_chunks)]
    CS[(conversation_summaries)]
    CM[(customer_support_memories)]
    ER[(memory_evidence_references)]
    GE[(memory_generation_events)]
    TS[(ticket_summary_snapshots)]

    UI --> API --> SVC
    SVC --> KD --> KC
    SVC --> CS
    SVC --> CM
    SVC --> ER
    SVC --> GE
    SVC --> TS
```

## Database inventory

| Table | Purpose |
|---|---|
| `knowledge_documents` | Tenant knowledge/policy source and lifecycle |
| `knowledge_chunks` | Chunked content + 384-d embedding |
| `conversation_summaries` | Versioned current conversation summary/facts/actions |
| `customer_support_memories` | Customer memory keys/values/confidence/verification |
| `memory_evidence_references` | Provenance links from memory/summary to support evidence |
| `memory_generation_events` | Generation/invalidation/redaction counters and metadata |
| `ticket_summary_snapshots` | Ticket-level generated summary snapshots + validation/provider metadata |

## Column-level ER diagram

```mermaid
erDiagram
    KNOWLEDGE_DOCUMENTS {
        uuid id PK
        uuid tenant_id FK
        string title
        string slug
        text description
        enum document_type
        enum status
        int version
        string source_name
        text source_uri
        string mime_type
        text original_content
        string content_hash
        string language
        jsonb tags
        jsonb document_metadata
        uuid created_by_id FK
        uuid activated_by_id FK
        datetime activated_at
        datetime archived_at
        text processing_error
        datetime created_at
        datetime updated_at
    }
    KNOWLEDGE_CHUNKS {
        uuid id PK
        uuid document_id FK
        int chunk_index
        string heading
        text content
        int token_count
        int character_count
        string content_hash
        vector embedding
        string embedding_model
        datetime embedded_at
        jsonb chunk_metadata
        datetime created_at
        datetime updated_at
    }
    CONVERSATION_SUMMARIES {
        uuid id PK
        uuid conversation_id FK
        uuid ticket_id FK
        int summary_version
        text summary_text
        text customer_request_summary
        text support_response_summary
        jsonb open_questions
        jsonb confirmed_facts_json
        jsonb unverified_claims_json
        jsonb recommended_next_actions_json
        int message_count
        uuid last_message_id FK
        datetime last_message_created_at
        string generated_by
        string generator_version
        boolean is_current
        datetime expires_at
        datetime invalidated_at
        text invalidation_reason
        datetime created_at
    }
    CUSTOMER_SUPPORT_MEMORIES {
        uuid id PK
        uuid customer_id FK
        string memory_type
        string memory_key
        jsonb memory_value_json
        numeric confidence
        string source_type
        uuid source_id
        boolean is_verified
        datetime valid_from
        datetime expires_at
        datetime invalidated_at
        text invalidation_reason
        datetime created_at
    }
    MEMORY_EVIDENCE_REFERENCES {
        uuid id PK
        uuid memory_id FK
        uuid conversation_summary_id FK
        uuid ticket_id FK
        uuid conversation_id FK
        uuid message_id FK
        uuid agent_run_id FK
        uuid approval_request_id FK
        string evidence_type
        string evidence_label
        datetime created_at
    }
    MEMORY_GENERATION_EVENTS {
        uuid id PK
        uuid customer_id FK
        uuid conversation_id FK
        uuid ticket_id FK
        string event_type
        string generator
        string generator_version
        int input_message_count
        int summaries_created
        int memories_created
        int memories_invalidated
        int redactions_applied
        jsonb metadata_json
        datetime created_at
    }
    TICKET_SUMMARY_SNAPSHOTS {
        uuid id PK
        uuid ticket_id FK
        string summary_type
        int summary_version
        text summary_text
        string source_version
        string provider
        string model_name
        string prompt_version
        boolean used_fallback
        string validation_result
        jsonb validation_violations
        boolean is_current
        text stale_reason
        jsonb context_json
        datetime generated_at
        datetime invalidated_at
    }

    KNOWLEDGE_DOCUMENTS ||--o{ KNOWLEDGE_CHUNKS : chunks
    CUSTOMER_SUPPORT_MEMORIES ||--o{ MEMORY_EVIDENCE_REFERENCES : evidence
    CONVERSATION_SUMMARIES ||--o{ MEMORY_EVIDENCE_REFERENCES : evidence
```

## Runtime sequence

```mermaid
sequenceDiagram
    participant UI as Ticket/Knowledge UI
    participant API as FastAPI
    participant Service as Knowledge/Memory Service
    participant DB as PostgreSQL + pgvector

    UI->>API: request context / knowledge
    API->>Service: tenant/ticket-scoped request
    Service->>DB: retrieve active documents/chunks or memory
    DB-->>Service: vector/text/evidence context
    Service-->>API: grounded context DTO
    API-->>UI: knowledge/memory context
```

## Invariants
Knowledge is tenant-owned at `knowledge_documents`. Memory provenance is explicit through `memory_evidence_references`; `source_id` in customer memory is intentionally a UUID payload field rather than a database foreign key.
