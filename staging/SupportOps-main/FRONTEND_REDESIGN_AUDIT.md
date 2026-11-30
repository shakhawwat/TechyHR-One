# SupportOps AI - Frontend Redesign Audit

## 1. Executive Summary
This document reports a comprehensive audit of the SupportOps AI frontend workspace. The objective is to define a strict redesign contract to guide future UI/UX improvements safely without altering business logic, API response schemas, or authorization rules. The codebase is functional, using Next.js 16 (App Router), React 19, and Tailwind CSS. The audit identifies terminology leaks, raw UUID exposures, non-functional/roadmap UI controls, and outlines exactly how current roles interact with the system.

## 2. Frontend Architecture
- **Framework & Version**: Next.js 16.3.0 (using experimental webpack build)
- **React Version**: React 19.2.4 (React DOM 19.2.4)
- **Package Manager**: npm (relying on `package-lock.json` and standard commands)
- **Frontend Source Root**: `/home/mithon-hossain/projects/supportops-ai/frontend/src`
- **Routing & Shell Structure**: 
  - Next.js App Router structure under `src/app/`
  - Global layout `src/app/layout.tsx` wraps all routes
  - Dashboard routes reside under `src/app/dashboard/` and share `src/app/dashboard/layout.tsx` (which renders the sidebar and top navigation shell)
  - Customer/support portal routes reside under `src/app/support/` and `/support/tickets/`
- **Data Fetching Layer**: TanStack Query (`@tanstack/react-query` version 5.101.2)
- **API Client**: Custom fetch wrapper in [client.ts](file:///home/mithon-hossain/projects/supportops-ai/frontend/src/lib/api/client.ts) supporting staff session (`supportops.staff.session`) and customer session (`supportops.customer.session`).
- **Realtime Infrastructure**: Server-Sent Events (SSE) implemented via text decoding stream fetch reader in [use-ticket-events.ts](file:///home/mithon-hossain/projects/supportops-ai/frontend/src/hooks/use-ticket-events.ts) for ticket presence, typing indicators, and message receipts.
- **Testing Setup**: Vitest (`vitest` 4.1.10) with JSDOM and MSW for unit/component tests, Playwright (`@playwright/test` 1.61.1) for end-to-end testing.

## 3. Authentication & Role Architecture
- **Auth Provider**: Managed via [auth-provider.tsx](file:///home/mithon-hossain/projects/supportops-ai/frontend/src/providers/auth-provider.tsx) which fetches `/auth/me` and extracts `role`.
- **Role Model**: SupportOps defines 4 roles: `administrator`, `supervisor`, `support_agent`, and `customer`.
- **Route Guards**: Evaluated dynamically client-side in the `AuthProvider` component. Specifically:
  - `support_agent` is restricted to paths starting with `/dashboard/tickets`
  - `supervisor` is allowed access to all dashboard paths except those starting with `/dashboard/evaluations`
  - `administrator` is allowed access to all dashboard paths (`/dashboard/*`)
  - Any violation triggers client-side redirecting to the role's landing route or `/forbidden`.

## 4. Tenant & Company Scoping
- **Model**: Backend is multi-tenant and uses tenant context (`Tenant`, `TenantMembership`). The frontend now resolves the active tenant via `/auth/tenant-context` after `/auth/me`.
- **Identifiers**: Exposes no tenant workspace switcher yet. The active tenant is the backend-validated default/requested tenant context.
- **Relationship**: User membership in a tenant remains isolated server-side. Staff API calls now send the backend-supported `X-Tenant-ID` header after tenant context resolves, and the backend revalidates membership on each tenant-scoped request.
- **Role Authority**: Dashboard navigation and route presentation use `TenantMembership.role` from tenant context when available. Legacy `User.role` remains only a local/dev fallback and customer-session discriminator.

## 5. Current Role Behavior
The following table describes the behavior of each role as defined in the current implementation:

| Role | Landing Route | Visible Navigation | Main Pages | Frontend Checks | Notes |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Administrator** | `/dashboard` | Overview, Employees, Queues & Specialties, Workforce Capacity, Approvals, SLA, Safety, Knowledge, Evaluations | All `/dashboard/*` paths | `pathname.startsWith("/dashboard")` | Full system control panel. |
| **Supervisor** | `/dashboard` | Overview, Team Inbox, Live Conversations, Approvals, Employees, Queues & Specialties, Workforce Capacity, SLA, Safety, Knowledge | `/dashboard/*` except evaluations | `!pathname.startsWith("/dashboard/evaluations")` | Operations Command Center. |
| **Support Agent** | `/dashboard/tickets` | My Inbox, Live Conversations, Waiting for Customer, Due Soon, Resolved, Knowledge (Restricted) | `/dashboard/tickets/*` only | `pathname.startsWith("/dashboard/tickets")` | Conversation Workspace. |
| **Customer** | `/support/claim` | None (Staff sidebar hidden) | `/support/*` only | Excluded from staff auth provider | Portal for tickets and submit forms. |

## 6. Route Inventory
*Refer to the detailed matrix in [FRONTEND_ROLE_ROUTE_MATRIX.md](file:///home/mithon-hossain/projects/supportops-ai/FRONTEND_ROLE_ROUTE_MATRIX.md).*

## 7. API / Hook Map
A repository-wide search of the frontend codebase reveals that all client communication goes through the centralized `apiRequest` in [client.ts](file:///home/mithon-hossain/projects/supportops-ai/frontend/src/lib/api/client.ts). 

- **Total Unique HTTP API Endpoint Paths**: 70
- **Total Query (GET) Endpoint Paths**: 37
- **Total Mutation (POST/PATCH/DELETE) Endpoint Paths**: 35
- **Total SSE/Event Endpoint Paths**: 2 (`/customer/tickets/${ticketId}/events` and `/staff/tickets/${ticketId}/events`)
- *(Note: 2 paths, `/customer/tickets/${ticketId}/messages` and `/evaluations/datasets`, are shared between GET and POST).*

### Query Endpoint Inventory (GET)
1. `/auth/me`
2. `/customer/tickets`
3. `/customer/tickets/${ticketId}`
4. `/customer/tickets/${ticketId}/messages`
5. `/analytics/overview`
6. `/analytics/tickets`
7. `/analytics/agent-runs`
8. `/analytics/approvals`
9. `/analytics/sla`
10. `/analytics/queues`
11. `/analytics/${name}` (Generic safety/memory)
12. `/assignments/agents`
13. `/assignments/agents/${agentProfileId}`
14. `/assignments/queues`
15. `/agent-runs`
16. `/ai/runs/${runId}`
17. `/traces/agent-runs/${validAgentRunId}`
18. `/traces/agent-runs/${agentRunId}/steps/${stepId}`
19. `/ai/approvals/${validApprovalId}`
20. `/ai/approvals/${validApprovalId}/${reviewSuffix}`
21. `/approvals`
22. `/evaluations/datasets/${datasetId}`
23. `/evaluations/datasets`
24. `/evaluations/executions/${executionId}`
25. `/evaluations/executions/${executionId}/results`
26. `/evaluations/executions`
27. `/evaluations/agent-runs/${runId}/history`
28. `/tickets`
29. `/tickets/${ticketId}`
30. `/tickets/by-number/${routeId}`
31. `/traces/tickets/${resolvedTicketId}`
32. `/memory/tickets/${resolvedTicketId}/context`
33. `/assignments/tickets/${resolvedTicketId}`
34. `/assignments/tickets/${resolvedTicketId}/history`
35. `/assignments/queues/${selectedQueueId}/workload`
36. `/assignments/agents/${agentProfileId}/workload`
37. `/tickets/${ticketId}/workspace`

### Mutation Endpoint Inventory (POST/PATCH/DELETE)
1. `/auth/login` (POST)
2. `/support/requests` (POST)
3. `/support/intake/evaluate` (POST)
4. `/customer/portal/claims/exchange` (POST)
5. `/storage/upload` (POST)
6. `/customer/tickets/${ticketId}/messages` (POST)
7. `/customer/tickets/${ticketId}/feedback` (POST)
8. `/customer/tickets/${ticketId}/resolution-confirmation` (POST)
9. `/customer/tickets/${ticketId}/feedback/decline` (POST)
10. `/customer/tickets/${ticketId}/presence` (POST)
11. `/staff/tickets/${ticketId}/presence` (POST)
12. `/customer/tickets/${ticketId}/typing` (POST)
13. `/staff/tickets/${ticketId}/typing` (POST)
14. `/customer/tickets/${ticketId}/messages/${messageId}/${receipt}` (POST)
15. `/staff/tickets/${ticketId}/messages/${messageId}/${receipt}` (POST)
16. `/tickets/${ticketId}/response-drafts` (POST)
17. `/tickets/${ticketId}/response-drafts/${draftId}` (PATCH)
18. `/tickets/${ticketId}/response-drafts/${draftId}/validate` (POST)
19. `/tickets/${ticketId}/response-drafts/${draftId}/discard` (POST)
20. `/tickets/${ticketId}/response-drafts/${draftId}/send` (POST)
21. `/ai/approvals/${validApprovalId}/approve` (POST)
22. `/ai/approvals/${validApprovalId}/reject` (POST)
23. `/evaluations/datasets/${datasetId}/activate` (POST)
24. `/evaluations/datasets/${datasetId}/execute` (POST)
25. `/assignments/agents/${agentProfileId}/queues` (POST)
26. `/assignments/agents/${agentProfileId}/queues/${queueId}` (DELETE)
27. `/assignments/tickets/${resolvedTicketId}/preview` (POST)
28. `/assignments/tickets/${resolvedTicketId}/reassign` (POST)
29. `/assignments/tickets/${resolvedTicketId}/manual-assign` (POST)
30. `/assignments/tickets/${resolvedTicketId}/unassign` (POST)
31. `/tickets/${ticketId}/internal-notes` (POST)
32. `/tickets/${ticketId}/internal-notes/${noteId}` (PATCH)
33. `/evaluations/datasets/${datasetId}/cases` (POST)
34. `/evaluations/datasets` (POST)
35. `/evaluations/agent-runs/${runId}` (POST)

---

## 8. Business-Logic Preservation Map
The frontend does not compute queue routing or SLA rules, but formats durations and checks local states:
- **Queue Load / Capacity calculations**: Located in [capacity.ts](file:///home/mithon-hossain/projects/supportops-ai/frontend/src/lib/workforce/capacity.ts) (Presentation Only).
- **Duration Formatting**: Located in [metric-adapters.ts](file:///home/mithon-hossain/projects/supportops-ai/frontend/src/lib/presentation/metric-adapters.ts) (Presentation Only).
- **Validation Rules**: Validation of response drafts is performed server-side via `POST /tickets/{ticketId}/response-drafts/{draftId}/validate`, but the frontend parses response violations (Business-Critical, keep as is).

---

## 9. Company-Wide Dashboard Data Support
Audit of data available for a company-wide SupportOps overview:
- **Supported Now**: Open conversations (`open_tickets`), Unassigned open tickets (`unassigned_open_tickets`), Awaiting customer response (`waiting_for_customer`), SLA at risk (`active_at_risk_tickets`), SLA warnings vs breaches (metrics available), Approvals outcomes, Agent runs by intent/risk.
- **Derivable Safely**: Average resolution time (computed as `average_resolution_time_seconds * 1000`).
- **Not Currently Supported**: Active agents presence count (API gap), Customer satisfaction/CSAT (API gap), AI resolution rate (API gap), actual live customers waiting on SupportOps (API gap).

### Proposed Company Overview KPIs

| Metric | Source Field / API | Semantic Meaning | Support Status | Recommended Label | Drill-down Destination |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Open Conversations** | `open_tickets` / `/analytics/overview` | Active open tickets in system | **SUPPORTED NOW** | Open Conversations | `/dashboard/tickets` |
| **Unassigned Open** | `unassigned_open_tickets` / `/analytics/overview` | Open tickets lacking an assigned agent | **SUPPORTED NOW** | Unassigned Open | `/dashboard/tickets?assignee=unassigned` |
| **Awaiting Customer** | `waiting_for_customer` / `/analytics/tickets` | Tickets waiting for customer reply | **SUPPORTED NOW** | Awaiting Customer Response | `/dashboard/tickets?status=waiting_for_customer` |
| **SLA At Risk** | `active_at_risk_tickets` / `/analytics/sla` | Active tickets nearing SLA breach | **SUPPORTED NOW** | SLA At Risk | `/dashboard/sla` |
| **Average Resolution** | `average_resolution_time_seconds` / `/analytics/overview` | Average ticket resolution duration | **SAFELY DERIVABLE** | Avg Resolution Time | None (Analytics) |

---

## 10. Administrator Experience Audit
- **Company Health / Metrics**: Supported now via `/analytics/overview`.
- **Team Directory**: Supported now via `/dashboard/employees` (queries `/assignments/agents`).
- **Queue Configuration**: Supported now via `/dashboard/queues`.
- **AI Quality**: Supported now via `/dashboard/evaluations/*`.
- **Integrations / Channels / Workspace switcher**: Unsupported (do not invent settings for these).

## 11. Supervisor Experience Audit
- **Urgent unassigned work**: Supported now via `unassigned_open_tickets`.
- **SLA Risks**: Supported now via `active_at_risk_tickets`.
- **Approvals**: Supported now via `/dashboard/approvals` list.
- **Agent workloads**: Supported now via `/dashboard/workforce`.

## 12. Support-Agent Experience Audit
- **Filters**: Minimal filters in agent ticket list (status: in_progress, resolved, etc.).
- **Columns**: Subject, Status, Queue, Priority, Assignee.
- **Workspace Layout**: Split screen panel (Conversation history + Response composer + Internal notes composer).

## 13. Search Audit
- **Global Search**: No backend search API exists for cross-entity querying. The sidebar search input is static or missing.
- **Local Search**: Found in `/dashboard/tickets` and `/dashboard/employees`. Client-side list-controls filtering.

## 14. Top Navigation Audit
- Renders page-specific subtitle information.
- Renders theme toggler (Sun/Moon).
- Renders disabled notifications bell.
- Renders profile badge with user initials and role label.

## 15. Navigation & Terminology Audit
*Refer to the detailed map in [FRONTEND_TERMINOLOGY_MAP.md](file:///home/mithon-hossain/projects/supportops-ai/FRONTEND_TERMINOLOGY_MAP.md).*

## 16. Internal Identifier Exposure
Exposures of raw UUIDs are prominent in:
- Ticket list page (`/dashboard/tickets` displays raw ticket IDs).
- Approval list page (`/dashboard/approvals` displays raw approval request IDs).
- Agent Runs list (`/dashboard/agent-runs` displays run UUIDs).
- Execution list (`/dashboard/evaluations/executions` displays execution IDs).

## 17. Misleading & Dead Controls
*Refer to the detailed issue register in [FRONTEND_UX_ISSUE_REGISTER.md](file:///home/mithon-hossain/projects/supportops-ai/FRONTEND_UX_ISSUE_REGISTER.md).*

## 18. Dashboard Information-Hierarchy Audit
Current dashboard begins with a warning box about development data, followed by a metrics grid, then displays an "API gaps / metrics roadmap" panel, and finally renders charts for ticket trends and agent runs. 
- *Recommendation*: Prioritize what requires immediate attention (e.g. pending approvals, SLA warning counters) at the top, and relegate long-term analytics/trends to a separate page or tab.

## 19. Table Audit
- **Tickets table**: Exposes raw UUIDs. Needs column reduction and a side drawer for ticket details.
- **Approvals table**: Exposes raw IDs. Needs list + detail or split workspace treatment.
- **Employees table**: Displays agent statuses and capacity metrics. Keep table but clean up columns.

## 20. Progressive Disclosure & Drawer Audit
Drawers do not currently exist in the layout. No reusable drawer pattern is available in the codebase. Confirmation modals exist for configuration actions, but sliding details sheets must be built from scratch.

## 21. Filter-Wall Audit
Local page filters are currently simple (Status, Queue). Avoid creating custom filter sidebars until server-backed query filters are implemented.

## 22. Realtime & Freshness Audit
Queries are managed via TanStack Query and SSE connection:

- **auth/me**: `staleTime` is 5 minutes, `refetchInterval` is none. Invalidated only when authorization tokens or storage events trigger.
- **analytics/* (Overview dashboard)**: `staleTime` is 45 seconds, `refetchInterval` is none. Manual refresh is enabled via the `PageHeader` refresh button.
- **workspace**: `staleTime` is 30 seconds, `refetchInterval` is 120 seconds if SSE is connected, or 60 seconds if SSE is disconnected (backup polling).
- **ticket (routeId)**: `staleTime` is 15 seconds, `refetchInterval` is none.
- **ticket-timeline**: `staleTime` is 20 seconds, `refetchInterval` is none.
- **ticket-context**: `staleTime` is 30 seconds, `refetchInterval` is none.
- **approval (validApprovalId)**: `staleTime` is 20 seconds, `refetchInterval` is none.
- **assignment-history**: `staleTime` is 15 seconds, `refetchInterval` is none.
- **queue-workload / agent-workload**: `staleTime` is 15 seconds, `refetchInterval` is none.

- **SSE Relationship**: Real-time events (typing indicators, presence updates, and message receipts) run on the background stream connection. When SSE receives updates, it calls invalidation functions to trigger React Query refetches.

## 23. Safety Zero-State Audit
The safety telemetry page currently renders "0" for unsafe drafts, unsupported claims, etc. It reads as an empty page. It should be refitted to read "0 issues detected - AI Guardrails Healthy" to convey system health clearly.

## 24. Knowledge / Memory Audit
The `/dashboard/memory` route is labeled "Knowledge" in the sidebar but displays memory summary metrics. These represent dynamic conversation memory context generated by the AI agent rather than static articles.

## 25. Evaluations / AI Quality Audit
The evaluations module is isolated to Administrator. It manages versioned test suites for verification of model response quality. It displays versioned datasets, execution logs, and regression differences.

## 26. Design-System Inventory
- **AppShell**: Structuring sidebar and topnav layout (Keep).
- **RoleAwareSidebar**: Role-based links rendering (Refine to hide forbidden links).
- **MetricCard**: Single metric visualization (Keep, clean up details labels).
- **StatusBadge**: Displays status tone (Keep).
- **LoadingSkeleton** / **ErrorState** / **EmptyState**: Reusable fallback controls (Keep).

## 27. P0 / P1 / P2 Issue Register
*Refer to the detailed issue register in [FRONTEND_UX_ISSUE_REGISTER.md](file:///home/mithon-hossain/projects/supportops-ai/FRONTEND_UX_ISSUE_REGISTER.md).*
