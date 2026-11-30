# SupportOps DevOps & Network Contract

**Status**: `VERIFIED CURRENT WORKING TREE`  
**Audience**: Senior DevOps / Infrastructure Engineers  
**Purpose**: This document defines the authoritative network, security, port, and dependency contracts of the SupportOps application as of the current working tree. It separates verified, implemented application facts from target deployment recommendations and design decisions that still belong to DevOps/product ownership.

---

## 1. Executive System Summary

SupportOps is an AI-powered customer support operations platform designed with a multi-tenant workspace architecture. It contains two main planes: a **Platform Control Plane** (cross-tenant administrative controls) and a **Tenant Operations Plane** (role-scoped ticketing and automation dashboard).

The system consists of the following runtime components:

*   **Next.js Frontend**: The browser-facing application providing the dashboard interface for staff roles (agents, supervisors, administrators) and customers. (*VERIFIED IMPLEMENTED*)
*   **FastAPI Backend**: The primary API application processing business logic, workflows, agent execution, database access, and integration handling. (*VERIFIED IMPLEMENTED*)
*   **PostgreSQL**: The primary relational datastore. (*VERIFIED IMPLEMENTED*)
*   **pgvector**: A PostgreSQL extension used to store, query, and rank knowledge embeddings for vector search features. (*VERIFIED IMPLEMENTED*)
*   **Redis**: In-memory cache and event broker used for realtime presence tracking, message typing indicators, and Server-Sent Events (SSE) Pub/Sub coordination. (*VERIFIED IMPLEMENTED*)
*   **Firebase Authentication / Admin SDK**: Integration used for verifying identity tokens from clients. (*VERIFIED IMPLEMENTED*)
*   **GroqCloud LLM Integration**: The default cloud LLM provider for support drafts, intent extraction, and policy retrieval. (*VERIFIED IMPLEMENTED*)
*   **Ollama Integration**: An optional, private local LLM provider used as an alternative to GroqCloud. (*VERIFIED CONFIGURABLE*)
*   **Storage Abstraction (Local/Object)**: Abstraction for file attachments supporting local directory storage or S3-compatible object storage. (*VERIFIED IMPLEMENTED*)
*   **Alembic Migrations**: Schema migration management tool. (*VERIFIED IMPLEMENTED*)

---

## 2. Current Application Topology

The runtime dependency graph operates under a strict tiered architecture. No browser client ever connects directly to PostgreSQL, Redis, Ollama, or third-party APIs (excluding Firebase client-side authentication).

```mermaid
graph TD
    Client[Internet / Public Ingress] -->|Port 3000| FE[Next.js Frontend]
    Client -->|Port 8000| BE[FastAPI Backend]
    FE -->|Internal HTTP| BE
    BE -->|Port 5432| DB[(PostgreSQL + pgvector)]
    BE -->|Port 6379| Cache[(Redis Pub/Sub)]
    BE -->|Port 443 HTTPS| Storage[Object Storage S3 API]
    BE -->|Port 443 HTTPS| FB[Firebase Admin SDK]
    BE -->|Port 443 HTTPS| Groq[GroqCloud API]
    BE -.->|Port 11434 HTTP| Ollama[Ollama API Optional]
```

### Communication Scopes
*   **Browser-Facing**: Next.js Frontend (port 3000) and FastAPI Backend (port 8000).
*   **Backend-Only (Private)**: PostgreSQL (port 5432) and Redis (port 6379). These must never be exposed to the public internet.
*   **Outbound HTTPS Egress**: Required from the FastAPI backend to GroqCloud (`https://api.groq.com`), Firebase API endpoints, and the S3-compatible object storage provider.
*   **Realtime Streaming**: Implemented via FastAPI Server-Sent Events (SSE) (endpoint `/api/v1/realtime/stream`) reading from Redis Pub/Sub channels.
*   **File Attachments**: Uploaded via the backend (`/api/v1/storage/upload`), which saves them using the configured provider. Downloads are requested via `/api/v1/storage/download/{storage_key}` and are proxied/streamed directly from the active storage provider by the backend (protecting raw storage credentials).

---

## 3. Traffic Flow Details

### A. Staff Browser Flow
1.  Browser sends HTTP requests to the Next.js Frontend.
2.  Next.js serves HTML/JS assets.
3.  Browser communicates with FastAPI Backend over HTTP/REST.
4.  FastAPI queries PostgreSQL and Redis to return responses.
5.  Requests are scoped by sending `X-Tenant-ID` headers for staff operations.

### B. Customer Support Flow
1.  Customer accesses the support routes (e.g. `/support/*`).
2.  Browser calls FastAPI backend (routes prefixed with `/customer` or `/support`).
3.  `client.ts` automatically filters out these routes, ensuring no staff `X-Tenant-ID` headers are injected.
4.  Authorization is enforced based on the customer's authenticated `UserRole.CUSTOMER` and ownership of the related resources in PostgreSQL.

### C. Realtime Flow (SSE)
1.  Browser establishes a persistent connection to the FastAPI endpoint: `/api/v1/realtime/stream`.
2.  FastAPI backend opens a Redis Pub/Sub subscription for the active ticket/tenant.
3.  When an event (message, typing change, presence update) occurs, the publishing backend publishes to the Redis channel.
4.  FastAPI receives the Redis event and pushes it to the browser as an SSE text stream.

### D. File Attachment Flow
1.  **Upload**: Browser posts `multipart/form-data` to `/api/v1/storage/upload`. FastAPI saves the file to the configured provider (Local directory or S3 bucket) and returns a unique `storage_key` (`tenants/{tenant_id}/{uuid}.{ext}`).
2.  **Download**: Browser requests `/api/v1/storage/download/{storage_key}`. FastAPI validates `TenantAuthContext` and resource ownership, streams the file from the storage provider, and pipes the output as a `StreamingResponse` to the client.

### E. AI / LLM Flow
1.  Backend gathers context (ticket data, customer history, order records, and vector-retrieved knowledge policy).
2.  Backend formats the draft prompt.
3.  If `LLM_PROVIDER=groq`, backend makes an outbound HTTPS call to GroqCloud (`api.groq.com/openai/v1/chat/completions`).
4.  If `LLM_PROVIDER=ollama`, backend makes an HTTP call to the configured private Ollama service (default `localhost:11434/api/chat`).
5.  No automatic fallback is implemented. If the selected provider is offline, the drafting function fails.

### F. Firebase Identity Flow
1.  Client browser authenticates against Firebase client libraries and obtains a Firebase ID token.
2.  Browser sends the Firebase ID token in the `Authorization: Bearer <token>` header to the FastAPI backend.
3.  FastAPI interceptor (`get_current_user` in `dependencies.py`) decodes the token.
4.  If it is not a locally signed JWT, it passes the token to the `FirebaseIdentityService` which invokes the Firebase Admin SDK (`auth.verify_id_token`) to verify the signature and email.
5.  If verified, it resolves the user profile from PostgreSQL by matching the `firebase_uid` (or email and linking).
6.  The backend then maps the user to their active workspace `TenantMembership` and permissions.

---

## 4. Port Matrix

| Port | Protocol | Source | Destination | Component | Purpose | Inbound/Outbound | Public/Private | Required/Optional | Evidence File |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **443** | TCP | Internet | Reverse Proxy | Load Balancer | Production HTTPS entrypoint | Inbound | Public | Required | `docs/security/*` |
| **80** | TCP | Internet | Reverse Proxy | Load Balancer | HTTP to HTTPS redirect | Inbound | Public | Optional | `docs/security/*` |
| **3000** | TCP | Reverse Proxy | Frontend Container | Next.js App | Serves frontend assets | Inbound | Private | Required | `frontend/Dockerfile` |
| **3100** | TCP | Host/E2E | Frontend Container | Next.js App | Local smoke-test mapping | Inbound | Local-Only | Optional | `frontend/package.json` |
| **8000** | TCP | Frontend/LB | Backend Container | FastAPI App | Backend REST API server | Inbound | Private | Required | `backend/Dockerfile` |
| **5432** | TCP | Backend | Database Container | PostgreSQL | Relational datastore | Inbound | Private Data | Required | `docker-compose.yml` |
| **6379** | TCP | Backend | Cache Container | Redis | Realtime states & Pub/Sub | Inbound | Private Data | Required | `docker-compose.yml` |
| **11434**| TCP | Backend | Ollama Service | Ollama API | Local LLM inference server | Inbound | Private Data | Optional | `backend/app/core/config.py` |
| **443** | TCP | Backend | GroqCloud API | `api.groq.com` | LLM text completions | Outbound | Public | Required (if Groq) | `backend/app/services/llm.py` |
| **443** | TCP | Backend | Firebase API | Google Auth APIs | Token signature validation | Outbound | Public | Required | `backend/app/services/firebase_identity.py` |
| **443** | TCP | Backend | Object Storage | S3 / Cloud API | File upload/download | Outbound | Public | Required (if S3) | `backend/app/services/storage.py` |

---

## 5. Public vs Private Network Classification

| Category | Components / Resources | Exposure | Hardening Requirement |
| :--- | :--- | :--- | :--- |
| **PUBLIC EDGE** | HTTPS Load Balancer, Ingress Controller | Public Internet | SSL/TLS termination, WAF, Rate limiting |
| **PRIVATE APPLICATION** | Next.js Frontend, FastAPI Backend | Internal VPC | Behind Load Balancer, only reachable through public ingress |
| **PRIVATE DATA** | PostgreSQL (with pgvector), Redis, Ollama (if enabled) | Internal VPC | Accessible *only* by Backend containers, no public routing |
| **EXTERNAL SaaS** | GroqCloud API, Firebase verification APIs, S3 Storage API | Outbound Public | Managed outbound firewall egress to verified domain endpoints only |
| **DEVELOPMENT ONLY** | Local file storage, port `3100` mappings, localhost URLs | None (Local Dev) | Bound to loopback interface (`127.0.0.1`) only |

---

## 6. Security Trust Boundaries

*   **Database & Cache Isolation**: No web browser or customer client is ever permitted to establish direct TCP connections to PostgreSQL (5432) or Redis (6379).
*   **Tenant Scoping**: All operations inside the `/dashboard` operations plane are scoped to a specific tenant ID. The client submits `X-Tenant-ID` headers which are validated against `TenantMembership` in the backend. 
*   **Header Exclusion Boundary**: Staff-level `X-Tenant-ID` headers are strictly stripped and never sent to `/auth/`, `/customer/`, or `/support/` routes, protecting customer and general endpoint isolation.
*   **Platform Control Plane**: `/platform/*` API routes require the caller to possess a `PlatformAccessRole.PLATFORM_ADMIN` record in the database. Tenant-level administrator roles do not grant access to the platform control plane.
*   **Firebase Trust Model**: Firebase is used strictly as an **Identity Provider (Authentication)**. SupportOps business authorization (Tenant memberships, user roles, permission checks) is loaded exclusively from PostgreSQL.
*   **Storage Access Control**: S3-compatible buckets and objects must be configured with private access lists (ACLs). Access is guarded by the backend `/storage/download` endpoint, which performs database-driven ownership checks before streaming data.

---

```mermaid
sequenceDiagram
    autonumber
    actor Client as Client Browser
    participant FB as Firebase Auth Server
    participant BE as FastAPI Backend
    participant DB as PostgreSQL
    
    Client->>FB: Authenticate credentials
    FB-->>Client: Return Firebase ID Token
    Client->>BE: Send ID Token in Authorization Header
    BE->>FB: Verify Token signature & claims
    BE->>DB: Query User & TenantMembership by firebase_uid
    DB-->>BE: Return active User Context
    BE-->>Client: Returns verified session context
```

*   **Identity Authentication**: Handled by Firebase Client libraries (browser-side) and verified by the Firebase Admin SDK in the backend via JWT decoding.
*   **Business Authorization**: Checked entirely inside SupportOps backend guards, evaluating standard `UserRole` (Customer, Agent, Supervisor, Administrator) and workspace assignments.

---

## 8. Health / Readiness Probes

### `GET /health/live`
*   **Auth**: Anonymous (None).
*   **Checks performed**: Returns static `"status": "ok"`, service identifier, and environment variable.
*   **Usage**: Suitable for container liveness probes (kubernetes, ECS) to identify process hangs.

### `GET /health/ready`
*   **Auth**: Anonymous (None).
*   **Checks performed**: Tests database connection (`check_database_connection`) and Redis ping (`check_redis_connection`). Returns `503 Service Unavailable` if either fails.
*   **Usage**: Suitable for readiness probes and load balancer health checks. Gates service entry to traffic during container rollouts.

---

## 9. Database Infrastructure

*   **Technology**: PostgreSQL (Recommended version 17).
*   **Driver**: `asyncpg` (Async connection pool via `async_sessionmaker`).
*   **Extensions**: Requires `pgvector` extension (`CREATE EXTENSION IF NOT EXISTS vector` executed by migrations).
*   **Alembic Head**: `a7b8c9d0e1f2` (Verified from current schema state).
*   **Migration Command**:
    ```bash
    cd backend
    /app/.venv/bin/alembic upgrade head
    ```
*   **DevOps Hardening**: Databases must be deployed on non-ephemeral managed storage (e.g. AWS RDS with Multi-AZ enabled).

---

## 10. Redis Infrastructure

*   **Usage**:
    *   **Presence**: Tracks if users are online (`presence_key(ticket_id, actor_role)`) with a heartbeat TTL of `60 seconds` (`PRESENCE_TTL_SECONDS`).
    *   **Typing State**: Tracks active text entries (`typing_key(ticket_id, actor_role)`) with a TTL of `6 seconds` (`TYPING_TTL_SECONDS`).
    *   **Pub/Sub Broker**: Handles inter-process communication for streaming realtime chat events.
*   **DevOps Hardening**: Redis must be configured with `appendonly yes` (AOF enabled). If Redis restarts, state will automatically restore. A failure of Redis will cause SSE, presence indicators, and typing notifications to be disabled, but basic HTTP REST operations will survive.

---

## 11. Storage Infrastructure

*   **Providers**: `local` (default) or `object` (S3-compatible).
*   **Object Keys**: Scoped under `tenants/{tenant_id}/{uuid4}.{ext}` to ensure clean logical prefix isolation.
*   **Streaming Pattern**: Next.js client does not access S3 directly. FastAPI backend proxies S3 downloads via `StreamingResponse` using S3 `get_object` file streams.
*   **DevOps Hardening**: The S3 bucket must block all public access (block public read/write). AWS IAM execution roles must grant read/write access to the FastAPI task definitions without hardcoding keys.

---

## 12. LLM / AI Network Dependencies

*   **GroqCloud**:
    *   Requires outbound HTTPS (port 443) access to `api.groq.com`.
    *   Failure yields fallback prompts or missing drafts; the application remains online.
*   **Ollama**:
    *   Requires HTTP access to `http://localhost:11434` (or configured Ollama URL).
    *   Optional dependency; only used if `LLM_PROVIDER=ollama`.

---

## 13. Firebase Configuration

*   **Backend secrets**: `FIREBASE_CREDENTIALS_PATH` points to the service account JSON file. This is a critical credential and must be injected via secrets managers (e.g. AWS Secrets Manager).
*   **Frontend public config**:
    *   `NEXT_PUBLIC_FIREBASE_API_KEY`
    *   `NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN`
    *   `NEXT_PUBLIC_FIREBASE_PROJECT_ID`
    *   `NEXT_PUBLIC_FIREBASE_STORAGE_BUCKET`
    *   `NEXT_PUBLIC_FIREBASE_MESSAGING_SENDER_ID`
    *   `NEXT_PUBLIC_FIREBASE_APP_ID`

---

## 14. Frontend ↔ Backend Production Routing

*   **Local Development**: Frontend reaches API directly via `NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000`.
*   **Production Ingress (DevOps Decision Required)**:
    *   **Option A (Recommended)**: Same-origin routing. Ingress load balancer maps all `/api/*` requests to the FastAPI backend, and all other requests to the Next.js frontend container. This eliminates cross-origin complexities and limits CORS exposure.
    *   **Option B**: Separate subdomains (e.g., `app.example.com` and `api.example.com`). Requires explicit CORS origin configuration on the backend (`CORS_ALLOWED_ORIGINS`).

---

## 15. Control Plane vs Tenant Plane

*   **Control Plane (`/platform`)**: Managed via `PlatformAccessRepository`. Requires the user to have platform administrative roles. Used to monitor all tenants, check statistics, and manage system status.
*   **Tenant Plane (`/dashboard`)**: Managed via `TenantMembership`. Confines agents and supervisors to their specific tenant workspace resources.

---

## 16. Containerization

*   **Backend Base Image**: `python:3.13-slim`. Exposes port `8000`. Runs under non-privileged user `supportops`.
*   **Frontend Base Image**: `node:24-alpine`. Exposes port `3000`. Runs under non-privileged user `node`.
*   **Environment Variables**: `NEXT_PUBLIC_*` variables are baked into the frontend image during the `npm run build` stage. Rebuilding the image is required if these variables change.

---

## 17. Secrets / Configuration Categories

| Variable Name | Category | Consumer | Production Storage Recommendation |
| :--- | :--- | :--- | :--- |
| `DATABASE_URL` | **BACKEND SECRET** | FastAPI Backend | AWS Secrets Manager (or RDS IAM Auth) |
| `REDIS_URL` | **BACKEND SECRET** | FastAPI Backend | Injected via environment variables |
| `GROQ_API_KEY` | **BACKEND SECRET** | FastAPI Backend | AWS Secrets Manager |
| `FIREBASE_CREDENTIALS_PATH` | **BACKEND SECRET** | FastAPI Backend | Mounted volume/file from Secrets Manager |
| `JWT_SECRET_KEY` | **BACKEND SECRET** | FastAPI Backend | AWS Secrets Manager |
| `LLM_PROVIDER` | **BACKEND NON-SECRET**| FastAPI Backend | Injected environment variable |
| `STORAGE_PROVIDER` | **BACKEND NON-SECRET**| FastAPI Backend | Injected environment variable |
| `NEXT_PUBLIC_API_BASE_URL` | **PUBLIC FRONTEND** | Next.js Frontend | Baked in during container build |

---

## 18. Production Ingress / Egress Rules

### INGRESS

| Source | Destination | Port | Protocol | Purpose | Allowed Exposure |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Public Internet | Load Balancer | 443 | TCP | HTTPS Ingress | Public |
| Load Balancer | Frontend Task | 3000 | TCP | Next.js container delivery | Private (VPC Only) |
| Load Balancer / FE | Backend Task | 8000 | TCP | FastAPI REST API access | Private (VPC Only) |
| Backend Task | DB Container | 5432 | TCP | PostgreSQL access | Private (VPC Only) |
| Backend Task | Cache Container | 6379 | TCP | Redis state access | Private (VPC Only) |

### EGRESS

| Source | Destination | Port | Protocol | Purpose | Required/Optional |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Backend Task | `api.groq.com` | 443 | TCP | LLM drafting | Required (if Groq) |
| Backend Task | Google APIs | 443 | TCP | Firebase token check | Required |
| Backend Task | S3 Endpoint | 443 | TCP | Object storage uploads | Required (if S3) |

---

## 19. Failure Dependency Matrix

| Failed Component | System Impact | Recovery Strategy |
| :--- | :--- | :--- |
| **PostgreSQL** | Complete service outage (FastAPI returns 503). | Enable RDS Multi-AZ failover. |
| **Redis** | Realtime features (SSE, presence, typing status) fail. | Enable automatic task restarts. |
| **GroqCloud** | AI drafting features fail; fallback prompts return empty values. | Graceful API error handling (user notification). |
| **Firebase** | Users cannot authenticate or log in. | Check status of external Google APIs. |
| **Object Storage**| File attachments cannot be uploaded or downloaded. | Multi-region bucket replication. |

---

## 20. Current vs Target Production State

### Current Implementation
*   Local filesystem used for default storage (`/tmp/supportops_storage`).
*   In-memory and local browser storage used for sessions.
*   Single-instance Docker Compose database and cache configurations.

### Production Design Still Required
*   VPC CIDR layouts and subnet topologies.
*   Application load balancer (ALB) route configurations.
*   Centralized logging (CloudWatch/Datadog) and tracing.
*   Secrets Manager setup.
*   Multi-AZ RDS database deployments.
*   AWS S3 IAM policy configurations.

---

## 21. DevOps Decision Register

| ID | Decision | Why Required | Options | Must decide before production? |
| :--- | :--- | :--- | :--- | :--- |
| **NET-01** | AWS Region | Latency and data residency. | `us-east-1`, `eu-west-1` etc. | **Yes** |
| **NET-02** | Ingress Routing | Cross-origin/CORS control. | Same-origin ALB vs Separate subdomains | **Yes** |
| **DB-01** | RDS Topology | HA and data persistence. | Single instance vs Multi-AZ Aurora | **Yes** |
| **STOR-01**| Object Storage | Persistent attachment files. | Local storage vs AWS S3 Bucket | **Yes** |
| **SEC-01** | Secrets | Credential security. | Environment variables vs AWS Secrets Manager| **Yes** |

---

```mermaid
graph TB
    subgraph Public Edge
        Route53[Amazon Route 53] -->|HTTPS 443| ALB[Application Load Balancer]
    end

    subgraph Private App Subnet
        ALB -->|Port 3000| FE[ECS Fargate: Frontend App]
        ALB -->|Port 8000| BE[ECS Fargate: Backend API]
    end

    subgraph Private Data Subnet
        BE -->|Port 5432| RDS[(RDS PostgreSQL + pgvector)]
        BE -->|Port 6379| ElastiCache[(ElastiCache Redis)]
        BE -->|HTTPS 443| S3[Amazon S3 Private Bucket]
    end

    subgraph External SaaS
        BE -->|HTTPS 443| Groq[GroqCloud API]
        BE -->|HTTPS 443| Firebase[Firebase Auth]
    end
```

---

## 23. Required Final Port Summary

*   **PUBLIC / EDGE**: `443` (HTTPS)
*   **PRIVATE APP**: `3000` (Next.js), `8000` (FastAPI)
*   **PRIVATE DATA**: `5432` (PostgreSQL), `6379` (Redis), `11434` (Ollama - Optional)
*   **LOCAL ONLY**: `3100` (Smoke tests)
*   **OUTBOUND**: `443` (Groq, Firebase, S3 compatible APIs)
