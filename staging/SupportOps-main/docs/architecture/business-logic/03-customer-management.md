# 03 — Customer Management

## Scope
Creates and maintains tenant-scoped customer profiles, links them to user identities, exposes authorized customer reads, and records customer feedback.

**Actors:** administrator for create/update; authorized customer/staff identities for reads; customer for feedback.

## Frontend ↔ Backend map

| Layer | Implementation |
|---|---|
| Frontend | Customer context in support portal and staff ticket workspace |
| API | `POST /customers`, `GET /customers/by-user/{user_id}`, `GET /customers/{customer_id}`, `PATCH /customers/{customer_id}` |
| Router | `backend/app/api/v1/customers.py` |
| Authorization | `TenantAdministratorContext`, `TenantAuthContext`, `ensure_customer_read_access()` |
| Service | `CustomerService` |
| Primary persistence | `customers`, linked `users`; customer experience feedback in `customer_feedback` |

```mermaid
flowchart LR
    FE[Customer/Staff UI]
    API[/customers APIs]
    AUTH[Tenant context + customer read access]
    SVC[CustomerService]
    USERS[(users)]
    CUST[(customers)]
    FB[(customer_feedback)]

    FE --> API --> AUTH --> SVC
    SVC --> CUST
    CUST --> USERS
    CUST --> FB
```

## Database inventory

| Table | Purpose |
|---|---|
| `users` | Email/full name and login identity associated with customer |
| `customers` | Tenant customer profile, external ID, phone, risk flag and metadata |
| `customer_feedback` | Per-ticket customer rating/comment |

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

    CUSTOMER_FEEDBACK {
        uuid id PK
        uuid ticket_id FK
        uuid customer_id FK
        int rating
        text comment
        datetime created_at
        datetime updated_at
    }

    USERS ||--o| CUSTOMERS : profile
    CUSTOMERS ||--o{ CUSTOMER_FEEDBACK : submits
```

## Runtime sequence

```mermaid
sequenceDiagram
    participant UI as Next.js
    participant API as /customers
    participant Auth as Tenant Authorization
    participant Service as CustomerService
    participant DB as PostgreSQL

    UI->>API: customer read/create/update request
    API->>Auth: resolve tenant + permission
    Auth->>DB: validate membership
    API->>Service: tenant_id + payload/id
    Service->>DB: read/write customers
    DB-->>Service: Customer
    Service-->>API: CustomerRead
    API-->>UI: authorized customer context
```

## Important data boundary
`customers` does **not** store the customer's email or full name. Those fields live in `users`; `customers.user_id` is the one-to-one link. This distinction should be preserved in UI/API architecture discussions.
