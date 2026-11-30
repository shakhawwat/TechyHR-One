# 05 — Support Intake

## Scope
Transforms a public customer support request into persistent customer/order/ticket/conversation/message workflow state and starts the support workflow.

**Actor:** customer using `/support`.

## Frontend ↔ Backend map

| Layer | Implementation |
|---|---|
| Frontend | `/support` intake flow; optional order verification |
| APIs | `POST /support/requests`, `POST /support/intake/evaluate`, `GET /orders/verify/public` |
| Backend entry | support intake router/service (`SupportRequestService.submit_request()` in repository handover docs) |
| Core outputs | customer/order resolution, ticket, conversation, initial message, agent workflow; customer portal claim where issued |
| Routing dependency | queue/assignment state may follow the created ticket |

```mermaid
flowchart LR
    C[Customer]
    FE[/support Intake UI]
    API[POST /support/requests]
    SVC[SupportRequestService]
    U[(users)]
    CU[(customers)]
    O[(orders)]
    T[(tickets)]
    CV[(conversations)]
    M[(messages)]
    CLAIM[(customer_portal_claims)]
    RUN[(agent_runs)]
    QE[(ticket_queue_entries)]

    C --> FE --> API --> SVC
    SVC --> U
    SVC --> CU
    SVC --> O
    SVC --> T --> CV --> M
    SVC --> RUN
    SVC --> CLAIM
    T --> QE
```

## Database inventory

| Table | Intake responsibility |
|---|---|
| `users` | Identity record associated with the customer |
| `customers` | Customer profile |
| `orders` | Optional verified order context |
| `tickets` | Primary support case |
| `conversations` | Conversation container |
| `messages` | Initial customer message |
| `customer_portal_claims` | Customer claim/access handoff when generated |
| `agent_runs` | AI/workflow execution linked to intake message |
| `ticket_queue_entries` | Queue scheduling state when ticket enters routing |

## Column-level ER diagram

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
    CUSTOMER_PORTAL_CLAIMS {
        uuid id PK
        string token_hash
        uuid user_id FK
        uuid customer_id FK
        uuid ticket_id FK
        uuid conversation_id FK
        datetime expires_at
        datetime used_at
        datetime revoked_at
        datetime created_at
        datetime updated_at
    }
    AGENT_RUNS {
        uuid id PK
        uuid ticket_id FK
        uuid conversation_id FK
        uuid triggering_message_id FK
        enum status
        string workflow_name
        string workflow_version
        string intent
        enum risk_level
        numeric confidence
        text draft_response
        boolean requires_approval
        jsonb state_json
        datetime started_at
        datetime completed_at
        datetime failed_at
        text error_message
        datetime created_at
        datetime updated_at
    }
    TICKET_QUEUE_ENTRIES {
        uuid id PK
        uuid ticket_id FK
        uuid queue_id FK
        string status
        string required_support_role
        int priority_rank
        int sla_risk_rank
        text scheduling_reason
        string assignment_method
        jsonb metadata_json
        datetime entered_at
        datetime assigned_at
        datetime created_at
        datetime updated_at
    }

    USERS ||--o| CUSTOMERS : profile
    CUSTOMERS ||--o{ ORDERS : owns
    CUSTOMERS ||--o{ TICKETS : opens
    ORDERS ||--o{ TICKETS : context
    TICKETS ||--o{ CONVERSATIONS : has
    CONVERSATIONS ||--o{ MESSAGES : contains
    TICKETS ||--o{ CUSTOMER_PORTAL_CLAIMS : claim
    TICKETS ||--o{ AGENT_RUNS : triggers
    TICKETS ||--o{ TICKET_QUEUE_ENTRIES : queues
```

## Runtime sequence

```mermaid
sequenceDiagram
    participant Customer
    participant FE as /support
    participant API as FastAPI
    participant Service as SupportRequestService
    participant DB as PostgreSQL
    participant AI as Agent Workflow

    Customer->>FE: submit support request
    FE->>API: POST /support/requests + Idempotency-Key
    API->>Service: validated intake
    Service->>DB: resolve/create customer + order context
    Service->>DB: create ticket + conversation + message
    Service->>AI: start support workflow
    AI->>DB: persist agent run/state
    Service-->>API: SupportRequestRead
    API-->>FE: ticket/portal handoff result
```

## Invariant
The intake endpoint orchestrates a graph of persistent support records; idempotency is used to avoid duplicating that workflow for repeated submissions.
