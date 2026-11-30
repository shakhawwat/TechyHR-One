# Request Lifecycle

Purpose: describe how HTTP requests move through the backend and frontend.

Audience: frontend and backend engineers.

Related documents: [authentication and RBAC](authentication-and-rbac.md), [../api/README.md](../api/README.md).

## Backend Lifecycle

```mermaid
sequenceDiagram
  participant Client
  participant Route as FastAPI route
  participant Auth as Auth dependency
  participant Service
  participant Repository
  participant DB as PostgreSQL
  Client->>Route: HTTP request
  Route->>Auth: Decode bearer token when required
  Auth->>DB: Load user
  Route->>Service: Validated Pydantic payload
  Service->>Repository: Domain persistence operation
  Repository->>DB: SQLAlchemy async query/mutation
  DB-->>Repository: ORM rows
  Repository-->>Service: Domain object
  Service-->>Route: Result DTO data
  Route-->>Client: Response schema
```

Routes inject `AsyncSession` through `get_db_session`. Role dependencies are declared in `app/core/authorization.py`. Exception handlers in `app/main.py` map selected domain errors to `404`, `409`, and `422`.

## Frontend Lifecycle

```mermaid
sequenceDiagram
  participant Page as Next.js page
  participant Auth as AuthProvider
  participant Query as React Query
  participant API as apiRequest
  participant Backend
  Auth->>Backend: GET /auth/me
  Backend-->>Auth: user role
  Page->>Query: mount enabled query
  Query->>API: request path and query
  API->>Backend: Bearer token request
  Backend-->>API: JSON or error
  Query-->>Page: data/loading/error state
```

Protected hooks should be gated before mount. A support agent should not mount supervisor analytics hooks just to receive `403`.
