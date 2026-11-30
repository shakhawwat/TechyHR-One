# 07 — Conversation & Messaging

## Scope
Persists customer/staff/AI messages, conversation status/channel, delivery/read state, and attachment references while supporting customer/staff realtime chat.

**Actors:** customer and assigned/authorized staff.

## Frontend ↔ Backend map

| Layer | Implementation |
|---|---|
| Frontend | shared chat UI, ticket workspace composer, customer ticket chat |
| Realtime hook | `src/hooks/use-ticket-events.ts` |
| Message APIs | customer/staff message endpoints, receipt endpoints, presence/typing endpoints |
| SSE | `/customer/tickets/{id}/events`, `/staff/tickets/{id}/events` |
| Persistence | conversation/message rows in PostgreSQL; realtime coordination through Redis |

```mermaid
flowchart LR
    UI[Shared Chat UI]
    API[Message / Conversation APIs]
    SSE[Authenticated SSE]
    C[(conversations)]
    M[(messages)]
    MA[(message_attachments)]
    TA[(ticket_attachments)]
    U[(users)]
    T[(tickets)]
    R[(Redis realtime state)]

    UI --> API --> C
    API --> M
    API --> MA
    API --> TA
    M --> U
    C --> T
    UI --> SSE --> R
    API --> R
```

## Database inventory

| Table | Purpose |
|---|---|
| `conversations` | Ticket conversation container and channel/status |
| `messages` | Message body/sender/visibility/receipts metadata |
| `message_attachments` | Message attachment storage references |
| `ticket_attachments` | Ticket-level attachment projection/index |
| `users` | Human sender identity |
| `tickets` | Parent support case |

## Column-level ER diagram

```mermaid
erDiagram
    TICKETS {
        uuid id PK
        uuid customer_id FK
        uuid tenant_id FK
        uuid assigned_to_id FK
        uuid order_id FK
        string ticket_number
        string subject
        text description
        text summary
        text customer_facing_summary
        text internal_ai_summary
        string subcategory
        string required_support_role
        string assignment_method
        datetime sla_due_at
        datetime assigned_at
        datetime first_response_at
        string feedback_state
        string created_by_source
        enum status
        enum priority
        enum category
        datetime resolved_at
        datetime closed_at
        datetime reopened_at
        string resolution_code
        text resolution_summary
        string closure_reason
        datetime last_status_changed_at
        datetime handoff_started_at
        datetime created_at
        datetime updated_at
    }
    CONVERSATIONS {
        uuid id PK
        uuid ticket_id FK
        enum status
        enum channel
        datetime last_message_at
        datetime created_at
        datetime updated_at
    }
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
    MESSAGES {
        uuid id PK
        uuid conversation_id FK
        uuid sender_id FK
        enum sender_type
        enum visibility
        text content
        text redacted_content
        boolean model_generated
        datetime delivered_at
        datetime read_at
        jsonb message_metadata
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
    TICKET_ATTACHMENTS {
        uuid id PK
        uuid ticket_id FK
        uuid message_id FK
        uuid source_message_attachment_id FK
        uuid uploaded_by_user_id FK
        string storage_key
        string file_name
        string content_type
        int file_size_bytes
        string visibility
        datetime created_at
        datetime updated_at
    }

    TICKETS ||--o{ CONVERSATIONS : has
    CONVERSATIONS ||--o{ MESSAGES : contains
    USERS ||--o{ MESSAGES : sends
    MESSAGES ||--o{ MESSAGE_ATTACHMENTS : attaches
    TICKETS ||--o{ TICKET_ATTACHMENTS : indexes
    MESSAGE_ATTACHMENTS ||--o{ TICKET_ATTACHMENTS : projects
```

## Runtime sequence

```mermaid
sequenceDiagram
    participant User
    participant FE as Next.js Chat
    participant API as FastAPI
    participant DB as PostgreSQL
    participant Redis

    User->>FE: open chat
    FE->>API: authenticated SSE stream
    API->>Redis: subscribe / presence state
    User->>FE: send message
    FE->>API: message POST
    API->>DB: persist message + attachment metadata
    API->>Redis: publish committed event
    API-->>FE: SSE update
    FE-->>User: render message / receipt state
```

## Invariant
Message durability is PostgreSQL-backed. Redis is realtime coordination, not the authoritative conversation history. `visibility` separates `customer_visible` from `staff_only` content.
