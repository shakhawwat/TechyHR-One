# 16 — Action Execution

## Classification
**Partial current capability — no first-class generic Action/ActionExecution ORM model exists in this branch.**

SupportOps already has the prerequisites for controlled action execution: structured AI state, cancellation eligibility rules, approval requests, response draft validation/sending, lifecycle transitions, and order/ticket state. What is not present is a generic persisted action command/execution ledger for commerce/CRM/billing connectors.

## Current frontend ↔ backend boundary

| Layer | Implemented today |
|---|---|
| Frontend | Ticket workspace response/action-oriented controls; approval UI |
| Decision primitive | `CancellationEligibilityService.evaluate()` returns `eligible`, `not_eligible`, or `manual_review` with reason codes and approval/refund metadata |
| Governance | `approval_requests` |
| Customer communication execution | validated `ticket_response_drafts` can be sent and linked to a persisted `messages` row |
| Ticket execution | lifecycle/assignment mutations update SupportOps-owned state |
| Missing generic layer | no `actions`, `action_executions`, `connector_commands`, or equivalent ORM table was found in the audited model registry |

```mermaid
flowchart LR
    UI[Agent / Supervisor Workspace]
    DEC[Decision / Eligibility Logic]
    AR[(agent_runs)]
    AP[(approval_requests)]
    D[(ticket_response_drafts)]
    T[(tickets)]
    O[(orders)]
    LE[(ticket_lifecycle_events)]
    EXT[External Commerce/CRM Execution]

    UI --> DEC
    DEC --> AR
    DEC --> O
    AR --> AP
    AP --> D
    D --> T
    T --> LE
    AP -. no generic executor model yet .-> EXT
```

## Current supporting database tables

| Table | Current role in action-like workflows |
|---|---|
| `agent_runs` | Proposed intent/risk/draft/approval requirement |
| `approval_requests` | Human governance state |
| `ticket_response_drafts` | Validated/sent response action state |
| `tickets` | Authoritative support-case mutation target |
| `orders` | Authoritative local commerce context used by eligibility logic |
| `ticket_lifecycle_events` | Audit trail for SupportOps lifecycle mutations |

## Column-level ER diagram — current persistence only

```mermaid
erDiagram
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

    ORDERS ||--o{ TICKETS : context
    TICKETS ||--o{ AGENT_RUNS : decision_runs
    AGENT_RUNS ||--o{ APPROVAL_REQUESTS : governs
    APPROVAL_REQUESTS ||--o{ TICKET_RESPONSE_DRAFTS : binds
    TICKETS ||--o{ TICKET_LIFECYCLE_EVENTS : mutates
```

## Current decision example

```mermaid
sequenceDiagram
    participant Workflow
    participant Eligibility as CancellationEligibilityService
    participant DB as PostgreSQL
    participant Supervisor

    Workflow->>DB: load verified order + knowledge context
    Workflow->>Eligibility: evaluate(order_context, knowledge_context, ownership_verified)
    Eligibility-->>Workflow: eligible/not_eligible/manual_review + reason codes + refund metadata
    Workflow->>DB: persist run/approval state
    alt approval required
        Supervisor->>DB: approve/reject through approval API
    end
    Note over Workflow,DB: No generic external action execution record exists yet
```

## Target gap, not current schema
A future generic executor would need a typed action proposal, idempotency key, target connector/resource, parameters, approval binding, execution status, external result/error, actor, timestamps and immutable audit history. Those should **not** be represented as existing tables until implemented through models/migrations.
