# Frontend-to-Backend Contract Matrix: SupportOps AI

## Recovery Update: 2026-07-27

This matrix was revalidated for the local recovery scope after restoring Compose-managed PostgreSQL and Redis.

Service root cause and repair:

- The project expects Compose-managed services from `docker-compose.yml`: PostgreSQL via `supportops-postgres` and Redis via `supportops-redis`.
- The shell inherited Snap VS Code / Podman variables that pointed static storage at `snap/code/253`, while existing container metadata referenced `snap/code/249`.
- Compose inspection was restored by unsetting Snap variables and using the real home/XDG paths. Existing containers and volumes were reused; no database volumes were deleted, reset, pruned, or recreated.

Service health evidence:

- `docker compose exec postgres pg_isready -U supportops -d supportops_db`: `/var/run/postgresql:5432 - accepting connections`
- `docker compose exec redis redis-cli ping`: `PONG`
- `pg_isready -h 127.0.0.1 -p 5432 -U supportops -d supportops_db`: `127.0.0.1:5432 - accepting connections`

Current recovered contracts:

| Frontend Route / Surface | Backend Contract | Finding | Status |
| :--- | :--- | :--- | :--- |
| `/dashboard/queues` | `GET /analytics/queues`, `GET /assignments/agents` | Queue page now keeps the React Query object intact, uses the actual `supervisor` role value, and no longer fails typecheck. | Fixed, frontend verified |
| `/dashboard/tickets/[ticketId]` | assignment preview/workload endpoints | Optional preview arrays and queue lists are now guarded; preview no longer causes TypeScript failure before required fields exist. | Fixed, frontend verified |
| `/support/tickets/[ticketId]` | customer ticket, messages, SSE, presence, typing, receipt endpoints | Customer message fixtures and receipt logic use canonical `sender_type`; realtime endpoints are explicitly modeled in tests. | Fixed, frontend verified |
| `/dashboard/tickets/[ticketId]/workspace` | `GET /tickets/{ticket_id}/workspace` | Workspace mapper avoids lazy `m.sender` access and returns `sender_user_id`, `sender_name`, and attachments from preloaded state. Live ticket `26503a68-7db2-46f1-a3ed-59c3d93ddd0d` returned HTTP 200 with no `MissingGreenlet`. | Fixed, backend and live verified |
| shared chat adapter | customer/staff message payloads | Staff sender identity now accepts both `sender_user_id` and legacy `sender_id`, preventing same-message author mismatch. | Fixed, frontend verified |
| customer-agent conversation E2E | customer portal, staff workspace, realtime, messages, visibility filtering | Canonical live flow passed after updating the E2E assertion from stale `sender_kind` to `sender_type`. | Fixed, E2E verified |
| simulation assignment flow | assignment membership validation | Existing active memberships no longer fail assignment because an agent already has 3 active specialties; capacity limit remains enforced for adding/activating memberships. | Fixed, backend verified |
| support-request idempotency | `POST /support/requests` with idempotency key | Test now verifies no duplicate workflow graph and exactly one idempotency-key message while preserving canonical intake answers in message history. | Fixed, backend verified |
| shared chat attachment upload | `POST /storage/upload`, `GET /storage/download/{storage_key}` | Uploads now use the canonical unprefixed backend route through the central API client. The stale `/api/v1/storage/upload` path returned 404 and is no longer generated. | Fixed, live verified |
| staff response composer | `POST /tickets/{ticket_id}/response-drafts/{draft_id}/send` | Staff composer attachments are submitted with the response-draft send request and persisted on the created support-agent message. | Fixed, backend and live verified |
| staff realtime | customer/staff SSE, heartbeat, receipt endpoints | Token changes rebuild realtime state; terminal `401`, `403`, and `404` stop SSE/heartbeat loops rather than reconnecting against stale auth. | Fixed, frontend verified |
| staff read receipts | `POST /customer/tickets/{ticket_id}/messages/{message_id}/read` | Workspace read receipts are now sent once per message ID per ticket/user view, preventing duplicate receipt posts after refetches. | Fixed, frontend verified |
| support-agent sidebar | `/dashboard/memory` / `/analytics/memory` | Memory analytics remains supervisor/admin-only and support agents see a disabled Knowledge entry instead of an active link that causes 403. | Fixed, live verified |
| public support intake | `/support/requests` | The public support CTA is disabled and submit is short-circuited while a request is pending/submitted, preventing accidental duplicate calls from rapid clicks. | Fixed, frontend verified |
| role-aware navigation | staff dashboard routes and role guards | Support-agent restricted routes are disabled/hidden instead of linked; supervisor/admin navigation now exposes implemented permitted surfaces; filtered ticket links match active state by query string. | Fixed in product-completion slice 1 |
| top navigation | shell-level context | Disabled “Search unavailable” control was removed and replaced with role-aware operational context. | Fixed in product-completion slice 1 |
| workspace next action | workspace allowed actions and links | Generic `Initiate Action` alert was replaced with a state-aware next-action panel that links to approval, conversation, composer, or permissions when available. | Fixed in product-completion slice 1 |
| workspace AI suggestions | `GET /tickets/{ticket_id}/workspace` | Backend now returns ranked `AISuggestionRead` records in `ai_context.suggestions` and `response_workflow.ai_suggestions`. Frontend renders label, customer-safe draft, human action, confidence, approval requirement, evidence disclosure, provider/fallback metadata, and attachment human-review notice. | Partially fixed in product-completion slice 2 |
| AI attachment boundary | workspace AI suggestions and drafting | Suggestions may use attachment availability/count only. No image bytes, image URLs, or image-content interpretation are sent to the AI path. | Fixed for current scope |

Remaining contract gates:

- No local recovery contract gates remain blocked.
- Production/staging readiness is still outside this recovery pass.

| Frontend Route | Hook / Function | Target Endpoint | Method | Required Role | Actual Caller Role | Contract / Audit Finding | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `/login` | `loginRequest` | `/auth/login` | POST | Public | Anonymous | Valid credentials return Bearer token. | PASS |
| All Dashboard Pages | `AuthProvider` | `/auth/me` | GET | AuthenticatedUser | All Staff Roles | Validated staff session. Stale token invalidation required on token switch. | PASS (with queryKey fix) |
| `/dashboard` | `useDashboardAnalytics` | `/analytics/overview`, `/analytics/tickets`, `/analytics/agent-runs`, `/analytics/approvals`, `/analytics/sla` | GET | SupervisorUser | Admin / Supervisor (Unfiltered for Agent) | Support Agent calling `/dashboard` received 403 Forbidden. Fixed by scoping enabled hook & redirect. | FIXED |
| `/dashboard/tickets/[ticketId]/workspace` | `useAgents` | `/assignments/agents` | GET | SupervisorUser | Support Agent | Support Agent workspace rendered `useAgents()`, causing 403. Fixed by adding role-check `enabled`. | FIXED |
| `/dashboard/employees` | `useAgents` | `/assignments/agents` | GET | SupervisorUser | Admin / Supervisor / Agent | Support Agent visiting employees page received 403. Fixed by role guard & enabled hook. | FIXED |
| `/dashboard/queues` | `useQueries`, `useAgents` | `/analytics/queues`, `/assignments/agents` | GET | SupervisorUser | Admin / Supervisor / Agent | Support Agent visiting queues received 403. Fixed by role guard & enabled hook. | FIXED |
| `/dashboard/workforce` | `useQueries`, `useAgents` | `/analytics/queues`, `/assignments/agents` | GET | SupervisorUser | Admin / Supervisor / Agent | Support Agent visiting workforce received 403. Fixed by role guard & enabled hook. | FIXED |
| `/dashboard/approvals` | `useAnalytics`, `useQuery` | `/analytics/approvals`, `/approvals` | GET | SupervisorUser / StaffUser | Admin / Supervisor | Approval list works for StaffUser; analytics metrics hook required SupervisorUser. Fixed role guard. | FIXED |
| `/dashboard/sla` | `useAnalytics` | `/analytics/sla` | GET | SupervisorUser | Admin / Supervisor | Requires SupervisorUser. Fixed role guard. | FIXED |
| `/dashboard/memory` | `useAnalytics` | `/analytics/memory` | GET | SupervisorUser | Admin / Supervisor | Requires SupervisorUser. Fixed role guard. | FIXED |
| `/dashboard/safety` | `useAnalytics` | `/analytics/safety` | GET | SupervisorUser | Admin / Supervisor | Requires SupervisorUser. Fixed role guard. | FIXED |
| `/support` | `submitSupportRequest`, `apiRequest` | `/orders/verify/public`, `/support/requests` | GET, POST | Public | Customer | Order verification requires exact match of `order_number` and `customer_email`. | PASS |
| `/support/claim` | `exchangeCustomerClaimToken` | `/portal/claims/exchange` | POST | Public (Claim Token) | Customer | Exchanges claim token for `supportops.customer.session`. Single-use token. | PASS |
| `/support/tickets/[id]` | `getCustomerTicket`, `getCustomerTicketMessages`, `useTicketEvents` | `/customer/tickets/{id}`, `/customer/tickets/{id}/messages`, `/customer/tickets/{id}/events` | GET | Customer | Customer | Customer ticket details, messages, and real-time SSE stream. Isolated customer token. | PASS |
| Shared chat composer | `uploadFile` | `/storage/upload` | POST | Customer or Staff | Customer / Staff | Canonical upload endpoint is unprefixed. Live customer and staff uploads returned HTTP 201; downloads returned HTTP 200 after backend restart. | PASS |
| Shared chat attachments | rendered message attachments | `/storage/download/{storage_key}` | GET | Authorized participant | Customer / Staff | Customer and staff attachments persisted, rendered after reload, and unauthorized cross-customer download returned HTTP 403. | PASS |
| `/dashboard/tickets/[ticketId]/workspace` | `sendResponseDraft` | `/tickets/{ticket_id}/response-drafts/{draft_id}/send` | POST | StaffUser | Staff | Payload supports response text plus attachments; persisted support-agent message retains attachment metadata. | PASS |
| Dashboard sidebar | `RoleAwareSidebar` | role-permitted dashboard routes | N/A | Staff roles | Staff roles | Support agent sees only agent-appropriate routes plus a disabled Knowledge explanation; supervisor/admin see implemented permitted management/analytics surfaces. | PASS |
| `/dashboard/tickets/[ticketId]/workspace` | `AIContextSection` | `ai_context.suggestions` | GET | StaffUser | Staff | Ranked backend-authored suggestions render in the AI panel. Insert action copies only `customer_reply` into the composer and does not send automatically. | PASS focused |
| AI drafting prompt | `SupportDraftingService` / `OllamaLLMProvider` | Local Ollama `qwen2.5:7b` when enabled | POST to Ollama | Backend internal | Staff suggestion flow | Prompt now separates known verified facts, missing information, conversation context, and relevant policy. Validator rejects redundant known-fact questions and unsupported future-action promises before text reaches the workspace. | PASS focused; full 20-scenario gate open |
| DB-backed workspace tests | `tests/integration/test_workspace.py` | PostgreSQL via asyncpg | Local DB socket | Backend test harness | Test runner | Sandbox blocked localhost sockets and made fixture login appear hung. Unsandboxed backend `.venv` run collected 10 and passed 10 in 4.64s. | Diagnosed; no app contract change |
| Login/session switching | `LoginPage`, `AuthProvider` | `/auth/login`, `/auth/me` | POST, GET | Staff roles | Same browser role switches | Login now resolves the authenticated role from `/auth/me` before landing. Auth identity changes cancel/remove authenticated query cache, preventing previous-role admin/supervisor data from remaining after support-agent login. | PASS focused; live role-switch gate open |
| Staff session replacement | `tokenStore`, `AuthProvider` | localStorage `supportops.staff.session`, `/auth/me` | Browser storage/event sync, GET | Staff roles | Same-tab and cross-tab staff sessions | The staff token is now bridged into React state. Same-tab token writes emit `supportops:staff-session-changed`; cross-tab replacements use the browser `storage` event. Previous authenticated queries are cancelled/removed and support-agent replacements land on `/dashboard/tickets`. | PASS focused; live multi-tab gate open |
| Authenticated request diagnostics | `get_current_user`, FastAPI middleware | Protected backend routes | Any protected method | Development/test only | Staff/customer bearer requests | With `AUTH_DIAGNOSTICS_ENABLED=true` and `ENVIRONMENT=development` or `test`, protected requests emit safe structured diagnostics: path, method, status, request id, user id/email/role, and short token fingerprint. Raw tokens, passwords, and claim tokens are not logged. | PASS static/backend lint; live diagnostic capture open |
| `/dashboard` role gate | `OverviewPage` | `/analytics/overview`, `/analytics/tickets`, `/analytics/agent-runs`, `/analytics/approvals`, `/analytics/sla` | GET | Supervisor/Admin | Support Agent | Support agents now render a redirecting inbox state and do not mount overview analytics hooks. Focused test observed 0 analytics calls. | PASS focused |
| Support-agent workspace | `AgentWorkspacePage` | `/assignments/agents` | GET | Supervisor/Admin | Support Agent | Workspace no longer loads the supervisor agent directory for support agents. Focused test observed 0 `/assignments/agents` calls. | PASS focused |
