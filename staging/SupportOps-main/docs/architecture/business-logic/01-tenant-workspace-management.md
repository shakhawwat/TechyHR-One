# 01 — Tenant & Workspace Management

## Scope
Controls workspace discovery, active-tenant handoff, tenant-local role resolution, and tenant-scoped API access.

**Actors:** authenticated staff/customer identities with one or more `TenantMembership` records.

## Frontend ↔ Backend

| Layer | Code-backed responsibility |
|---|---|
| Frontend auth context | Bootstraps `/auth/me` → `/auth/tenant-memberships` → `/auth/tenant-context` |
| API client | Adds `X-Tenant-ID` after active tenant resolution |
| Backend router | `backend/app/api/v1/auth.py` |
| Repository | `TenantMembershipRepository.list_active_memberships_for_user()` |
| Authority | Backend validates active user, membership, tenant status, and membership role |

```mermaid
flowchart LR
    U[Authenticated User]
    FE[AuthProvider / tenant handoff]
    API1[GET /auth/tenant-memberships]
    API2[GET /auth/tenant-context]
    REPO[TenantMembershipRepository]
    USERS[(users)]
    MEMBERS[(tenant_memberships)]
    TENANTS[(tenants)]

    U --> FE --> API1 --> REPO
    REPO --> USERS
    REPO --> MEMBERS
    REPO --> TENANTS
    FE -->|selected X-Tenant-ID| API2
    API2 --> MEMBERS
    API2 --> TENANTS
```

## Database inventory

| Table | Important columns | Purpose |
|---|---|---|
| `tenants` | `id`, `name`, `slug`, `status`, `created_at`, `updated_at` | Workspace identity/state |
| `tenant_memberships` | `id`, `tenant_id`, `user_id`, `role`, `is_active`, `created_at`, `updated_at` | User-to-workspace authorization |
| `users` | `id`, `email`, `firebase_uid`, `role`, `is_active`, `created_at`, `updated_at` | Global identity record |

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

    TENANTS {
        uuid id PK
        string name
        string slug
        enum status
        datetime created_at
        datetime updated_at
    }

    TENANT_MEMBERSHIPS {
        uuid id PK
        uuid tenant_id FK
        uuid user_id FK
        enum role
        boolean is_active
        datetime created_at
        datetime updated_at
    }

    USERS ||--o{ TENANT_MEMBERSHIPS : has
    TENANTS ||--o{ TENANT_MEMBERSHIPS : contains
```

## Runtime sequence

```mermaid
sequenceDiagram
    participant FE as Next.js AuthProvider
    participant API as FastAPI /auth
    participant Repo as TenantMembershipRepository
    participant DB as PostgreSQL

    FE->>API: GET /auth/me
    API-->>FE: SupportOps user
    FE->>API: GET /auth/tenant-memberships
    API->>Repo: list_active_memberships_for_user(user.id)
    Repo->>DB: users + tenant_memberships + tenants
    DB-->>Repo: active memberships
    API-->>FE: 0 / 1 / many memberships
    FE->>API: GET /auth/tenant-context + X-Tenant-ID
    API->>DB: revalidate membership + tenant
    API-->>FE: tenant_id + membership role + permissions
```

## Invariant
`X-Tenant-ID` selects context; it never grants access by itself. `TenantMembership.role` is the tenant-local role authority.
