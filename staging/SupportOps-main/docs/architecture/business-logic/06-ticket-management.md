# 06 — Ticket Management

## Scope
Owns the support case record and composes customer/order context, assignment, notes, drafts, attachments, and lifecycle history into staff/customer ticket experiences.

**Actors:** support agent, supervisor, administrator, ticket-owning customer through customer portal endpoints.

## Frontend ↔ Backend map

| Layer | Implementation |
|---|---|
| Frontend | `/dashboard/tickets`, ticket workspace, customer ticket pages |
| Staff APIs | `GET /tickets`, `GET /tickets/{id}`, `GET /tickets/by-number/{number}`, `GET /tickets/{id}/workspace` |
| Workspace mutations | internal notes, lifecycle, response draft, assignment endpoints |
| Backend | ticket query/workspace/lifecycle services with tenant + assignment authorization |
| Primary store | `tickets`; related tables below |

```mermaid
flowchart LR
    FE[Ticket List / Workspace]
    API[Ticket APIs]
    AUTH[Tenant + Staff/Customer Authorization]
    SVC[Ticket Query / Workspace Services]
    T[(tickets)]
    C[(customers)]
    O[(orders)]
    N[(ticket_internal_notes)]
    D[(ticket_response_drafts)]
    A[(ticket_attachments)]
    AS[(ticket_assignments)]
    LE[(ticket_lifecycle_events)]

    FE --> API --> AUTH --> SVC --> T
    SVC --> C
    SVC --> O
    SVC --> N
    SVC --> D
    SVC --> A
    SVC --> AS
    SVC --> LE
```

## Database inventory

| Table | Purpose |
|---|---|
| `tickets` | Authoritative case state |
| `customers` | Case owner |
| `orders` | Optional commerce context |
| `ticket_internal_notes` | Staff-only collaboration |
| `ticket_response_drafts` | Editable/validated response workflow |
| `ticket_attachments` | Ticket-level attachment index |
| `ticket_assignments` | Active/historical assignment |
| `ticket_lifecycle_events` | State transition audit |

## Column-level ER diagram

```mermaid
erDiagram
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
    TICKET_INTERNAL_NOTES {
        uuid id PK
        uuid ticket_id FK
        uuid author_user_id FK
        text body
        boolean is_edited
        datetime edited_at
        datetime created_at
        datetime updated_at
    }
    TICKET_RESPONSE_DRAFTS {
        uuid id PK
        uuid ticket_id FK
        uuid author_user_id FK
        uuid source_agent_run_id FK
        uuid approval_request_id FK
        uuid sent_message_id FK
        text original_ai_text
        text current_text
        enum status
        datetime sent_at
        int version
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
    TICKET_ASSIGNMENTS {
        uuid id PK
        uuid ticket_id FK
        uuid queue_id FK
        uuid agent_profile_id FK
        uuid assigned_by_user_id FK
        string assignment_source
        text assignment_reason
        string status
        datetime assigned_at
        datetime unassigned_at
        datetime created_at
        datetime updated_at
    }
    TICKET_LIFECYCLE_EVENTS {
        uuid id PK
        uuid ticket_id FK
        string from_status
        string to_status
        string event_type
        uuid actor_user_id FK
        string source
        text reason
        string resolution_code
        string closure_reason
        jsonb metadata_json
        datetime created_at
    }

    CUSTOMERS ||--o{ TICKETS : opens
    ORDERS ||--o{ TICKETS : contextualizes
    TICKETS ||--o{ TICKET_INTERNAL_NOTES : notes
    TICKETS ||--o{ TICKET_RESPONSE_DRAFTS : drafts
    TICKETS ||--o{ TICKET_ATTACHMENTS : attachments
    TICKETS ||--o{ TICKET_ASSIGNMENTS : assignments
    TICKETS ||--o{ TICKET_LIFECYCLE_EVENTS : history
```

## Runtime sequence

```mermaid
sequenceDiagram
    participant Agent
    participant UI as Next.js Ticket Workspace
    participant API as FastAPI
    participant Service as Ticket Workspace Service
    participant DB as PostgreSQL

    Agent->>UI: open ticket
    UI->>API: GET /tickets/{id}/workspace
    API->>Service: authorized tenant-scoped request
    Service->>DB: ticket + customer/order + assignment + notes/drafts/attachments/history
    DB-->>Service: related persisted state
    Service-->>API: workspace DTO
    API-->>UI: render operational workspace
```
