# 18 — External Integrations

## Classification
**Limited integration boundary is present; there is no first-class tenant integration/connector configuration model in the audited ORM.**

The current code persists identifiers and source metadata that can originate from outside SupportOps, uses local attachment storage, optionally calls Ollama, and verifies Firebase identity on the backend. It does not yet expose a generic Shopify/Stripe/CRM/ERP connector architecture with persisted credentials/configuration/execution history.

## Current frontend ↔ backend boundary

| Boundary | Current implementation |
|---|---|
| Firebase | Backend Firebase Admin token verification; `users.firebase_uid` links identity |
| LLM | Optional Ollama provider used by drafting/AI service |
| Commerce context | Local `orders`, `customers.external_customer_id`, tracking/shipment fields; not a generic commerce connector |
| Knowledge source | `knowledge_documents.source_name`, `source_uri`, `mime_type` preserve source metadata |
| Files | `message_attachments` / `ticket_attachments` persist `storage_key` to local storage service |
| Missing generic layer | no `integrations`, `connector_accounts`, OAuth credential, webhook subscription, or external action execution ORM model found |

```mermaid
flowchart LR
    FE[Next.js Frontend]
    API[FastAPI]
    FB[Firebase Identity]
    LLM[Optional Ollama]
    STORE[Local File Storage]
    U[(users)]
    C[(customers)]
    O[(orders)]
    SE[(shipment_events)]
    KD[(knowledge_documents)]
    MA[(message_attachments)]
    FUTURE[Shopify / Stripe / CRM / ERP Connectors]

    FE --> API
    API --> FB
    FB --> U
    API --> LLM
    API --> STORE
    STORE --> MA
    API --> C
    API --> O
    API --> SE
    API --> KD
    API -. no generic connector model yet .-> FUTURE
```

## Current external-reference database tables

| Table | External/integration-relevant columns |
|---|---|
| `users` | `firebase_uid` |
| `customers` | `external_customer_id`, `metadata_json` |
| `orders` | `order_number`, `tracking_number`, order/payment/fulfillment state |
| `shipment_events` | carrier/event/source/retrieval metadata |
| `knowledge_documents` | source name/URI/MIME/content hash/source metadata |
| `message_attachments` | storage key/file metadata |

## Column-level ER diagram — current persistence only

```mermaid
erDiagram
    USERS {
        uuid id PK
        string email
        string firebase_uid
        string hashed_password
        string full_name
        enum role
        boolean is_active
        datetime created_at
        datetime updated_at
    }
    CUSTOMERS {
        uuid id PK
        uuid user_id FK
        uuid tenant_id FK
        string external_customer_id
        string phone
        boolean risk_flag
        jsonb metadata_json
        datetime created_at
        datetime updated_at
    }
    ORDERS {
        uuid id PK
        uuid customer_id FK
        uuid tenant_id FK
        string order_number
        string tracking_number
        enum status
        enum payment_status
        enum fulfillment_status
        string currency
        numeric subtotal_amount
        numeric shipping_amount
        numeric tax_amount
        numeric total_amount
        datetime placed_at
        datetime shipped_at
        datetime delivered_at
        datetime cancelled_at
        datetime created_at
        datetime updated_at
    }
    SHIPMENT_EVENTS {
        uuid id PK
        uuid order_id FK
        string tracking_number
        string carrier
        string event_code
        string event_status
        text event_description
        string event_location
        datetime occurred_at
        string source
        datetime retrieved_at
        datetime created_at
        datetime updated_at
    }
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
    MESSAGE_ATTACHMENTS {
        uuid id PK
        uuid message_id FK
        uuid uploader_user_id FK
        string storage_key
        string file_name
        string content_type
        int file_size_bytes
        datetime created_at
        datetime updated_at
    }

    USERS ||--o| CUSTOMERS : profile
    CUSTOMERS ||--o{ ORDERS : commerce_context
    ORDERS ||--o{ SHIPMENT_EVENTS : external_tracking
```

## Current runtime boundaries

```mermaid
sequenceDiagram
    participant FE as Next.js
    participant API as FastAPI
    participant Firebase
    participant Ollama
    participant Store as Local Storage
    participant DB as PostgreSQL

    FE->>API: bearer-authenticated request
    API->>Firebase: verify Firebase ID token when Firebase token used
    Firebase-->>API: verified identity
    API->>DB: resolve users.firebase_uid + SupportOps authorization
    opt AI drafting enabled
        API->>Ollama: model request
        Ollama-->>API: candidate draft
    end
    opt attachment upload/download
        API->>Store: write/read storage object
        API->>DB: persist storage_key + file metadata
    end
```

## Target gap, not current schema
A production connector platform would need tenant-owned provider configuration, encrypted credential references, scopes, webhook subscriptions, sync cursors, external object mappings, health state, rate-limit state, typed action execution/idempotency, failures/retries and audit history. Those are future requirements, not current database entities.
