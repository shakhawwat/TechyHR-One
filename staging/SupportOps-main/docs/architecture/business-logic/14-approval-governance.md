# 14 — Approval & Governance

## Scope
Creates and resolves human approval gates for AI/support actions, binds decisions to an `AgentRun`, records reviewer identity/notes/metadata, links approved draft workflows, and emits approval notifications.

**Actors:** staff can read approval context; supervisor performs approve/reject decisions.

## Frontend ↔ Backend map

| Layer | Implementation |
|---|---|
| Frontend | `/dashboard/approvals`, ticket response workflow |
| APIs | `GET /approvals`, `/ai/approvals/{id}/approve`, `/ai/approvals/{id}/reject` |
| Backend | approval routes + `ApprovalService`/approval query services |
| Governance link | `approval_requests.agent_run_id` is mandatory |
| Draft link | `ticket_response_drafts.approval_request_id` is nullable and records bound draft approval |

```mermaid
flowchart LR
    UI[Supervisor Approval UI]
    API[Approval APIs]
    SVC[ApprovalService]
    AR[(agent_runs)]
    AP[(approval_requests)]
    U[(users)]
    D[(ticket_response_drafts)]
    N[(notifications)]

    UI --> API --> SVC
    SVC --> AP
    AP --> AR
    AP --> U
    AP --> D
    SVC --> N
```

## Database inventory

| Table | Purpose |
|---|---|
| `approval_requests` | Approval state/reason/draft/reviewer/metadata |
| `agent_runs` | AI/workflow source that requires approval |
| `users` | Requested-by/reviewed-by human identity |
| `ticket_response_drafts` | Draft bound to approval and later sent message |
| `notifications` | Approval-required/supervisor-review notification records |

## Column-level ER diagram

```mermaid
erDiagram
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
    APPROVAL_REQUESTS {
        uuid id PK
        uuid agent_run_id FK
        uuid requested_by_id FK
        uuid reviewed_by_id FK
        enum status
        text reason
        text draft_content
        text reviewer_notes
        jsonb approval_metadata
        datetime reviewed_at
        datetime expires_at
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
    NOTIFICATIONS {
        uuid id PK
        string notification_type
        string category
        string priority
        string title
        text message
        uuid ticket_id FK
        uuid assignment_id FK
        uuid approval_request_id FK
        uuid queue_id FK
        string source_event_type
        string deduplication_key
        jsonb metadata_json
        datetime created_at
        datetime expires_at
    }

    AGENT_RUNS ||--o{ APPROVAL_REQUESTS : requires
    USERS ||--o{ APPROVAL_REQUESTS : requests_reviews
    APPROVAL_REQUESTS ||--o{ TICKET_RESPONSE_DRAFTS : governs
    APPROVAL_REQUESTS ||--o{ NOTIFICATIONS : alerts
```

## Runtime sequence

```mermaid
sequenceDiagram
    participant AI as Agent Workflow
    participant DB as PostgreSQL
    participant UI as Supervisor UI
    participant API as Approval API
    participant Service as ApprovalService

    AI->>DB: create approval_requests(status=pending)
    UI->>API: GET /approvals
    API->>DB: list tenant-authorized approvals
    API-->>UI: pending approval context
    UI->>API: approve/reject
    API->>Service: reviewer + decision + notes
    Service->>DB: update status/reviewed_by/reviewed_at
    Service->>DB: update linked workflow/draft as applicable
    API-->>UI: authoritative decision result
```

## Invariant
Approval is a persisted governance state, not a frontend modal flag. The authoritative decision is recorded with reviewer identity and timestamp and is linked to the originating agent run.
