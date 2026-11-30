# 02 — User & RBAC Management

## Scope
Manages SupportOps user identity records, global legacy roles, tenant-local roles, account activation, Firebase linkage, and staff profile linkage.

**Actors:** administrator, supervisor for allowed user creation, authenticated users for self identity/permissions.

## Frontend ↔ Backend map

| Layer | Implementation |
|---|---|
| Frontend | Login/AuthProvider, role-aware navigation, employee/admin surfaces |
| Auth APIs | `POST /auth/login`, `GET /auth/me`, `GET /auth/permissions` |
| User APIs | `POST /users`, `GET /users`, `GET /users/{id}`, `PATCH /users/{id}` |
| Backend | `backend/app/api/v1/auth.py`, `backend/app/api/v1/users.py` |
| Services | `AuthService`, `UserService`, `ensure_user_create_allowed()` |
| Security authority | backend authorization dependencies + `TenantMembership.role` for tenant-local role |

```mermaid
flowchart LR
    UI[Login / Admin Employees UI]
    AUTH[AuthProvider]
    AAPI[/auth APIs]
    UAPI[/users APIs]
    AS[AuthService]
    US[UserService]
    USERS[(users)]
    TM[(tenant_memberships)]
    TEN[(tenants)]
    SAP[(support_agent_profiles)]

    UI --> AUTH --> AAPI --> AS --> USERS
    UI --> UAPI --> US --> USERS
    AAPI --> TM
    TM --> TEN
    US --> SAP
```

## Database inventory

| Table | Role in this domain |
|---|---|
| `users` | Identity, Firebase UID, password hash, legacy/global role, active state |
| `tenant_memberships` | Tenant-local role and active membership |
| `tenants` | Workspace state required for membership authorization |
| `support_agent_profiles` | Tenant-local operational profile for support agents |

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

    SUPPORT_AGENT_PROFILES {
        uuid id PK
        uuid user_id FK
        uuid tenant_id FK
        string availability_status
        boolean is_assignable
        int max_active_assignments
        datetime current_shift_started_at
        datetime created_at
        datetime updated_at
    }

    USERS ||--o{ TENANT_MEMBERSHIPS : memberships
    TENANTS ||--o{ TENANT_MEMBERSHIPS : authorizes
    USERS ||--o{ SUPPORT_AGENT_PROFILES : operational_profile
    TENANTS ||--o{ SUPPORT_AGENT_PROFILES : scopes
```

## Runtime sequence

```mermaid
sequenceDiagram
    participant UI as Next.js
    participant API as FastAPI
    participant Auth as Authorization
    participant Service as UserService/AuthService
    participant DB as PostgreSQL

    UI->>API: authenticated user request
    API->>Auth: validate identity + role/context
    Auth->>DB: users / tenant_memberships / tenants
    UI->>API: create/update/list user
    API->>Service: validated mutation/query
    Service->>DB: users (+ profile/member relations as applicable)
    DB-->>Service: persisted user
    Service-->>API: UserRead
    API-->>UI: role-aware result
```

## Important invariants

- `users.role` remains a legacy/global role field; tenant-scoped UI/authorization should prefer `tenant_memberships.role`.
- `firebase_uid` identifies the Firebase-linked identity but does not carry SupportOps permissions.
- The backend prevents an administrator from deactivating their own account through the current user update route.
