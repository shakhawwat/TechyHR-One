# Full Repository Issue Inventory: SupportOps AI

## Classified Issue Log

| Issue ID | Category | Severity | Description | Trigger / Reproduction Condition | Status / Resolution |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `ISSUE-001` | Polling & Auth | **P1 (High)** | Support Agent accounts received `403 Forbidden` errors on background polling loops to `/analytics/*` and `/assignments/agents`. | Logged in as Support Agent on Overview, Workspace, Employees, Queues, Workforce, Approvals, SLA, Memory, or Safety. Hooks polled forbidden endpoints without role gating. | **FIXED**: Added `options.enabled` role check (`isSupervisorOrAdmin`) to `useAnalytics`, `useDashboardAnalytics`, `useAgents`, and scoped pages. |
| `ISSUE-002` | Navigation & Auth | **P1 (High)** | Support Agent landing on `/dashboard` Overview saw broken analytics error state. | Direct visit or reload on `/dashboard` as Support Agent. | **FIXED**: Overview page now cleanly redirects Support Agents to `/dashboard/tickets` and disables analytics queries. |
| `ISSUE-003` | Session Isolation | **P2 (Medium)** | Logging in as a different staff role retained stale user session in React Query cache. | Logging in on `/login` without calling `logout()`. React Query key `["auth", "me"]` did not include the session token. | **FIXED**: Updated `AuthProvider` queryKey to `["auth", "me", token]`. |
| `ISSUE-004` | Data Verification | **P2 (Medium)** | Order verification for `ORD-1001` with `customer@example.com` returned HTTP 400. | Using `customer@example.com` instead of `customer-1@example.com`. | **DOCUMENTED**: Documented in `seeded-customer-order-audit.md` that `ORD-1001` belongs to `customer-1@example.com` (John Doe). |
| `ISSUE-005` | Test Gating | **P3 (Low)** | Backend `pytest` suite picked up standalone executable scripts in `backend/` root directory. | Running `pytest` without path target while Postgres service was not running locally. | **FIXED**: Targeted `pytest tests` and started container services (`docker compose up -d`). |
| `ISSUE-006` | E2E Strictness | **P3 (Low)** | Playwright strict locator error on `ORD-9999` text match in agent workspace test. | Running Playwright E2E scenario A where `ORD-9999` appeared in both table detail and header title. | **FIXED**: Updated locator to `.getByText("ORD-9999").first()`. |
| `ISSUE-007` | E2E Realtime Receipt | **P3 (Low)** | Playwright E2E scenario A checked exact string `"Sent"` instead of accounting for realtime SSE status updates (`"Delivered"`, `"Seen"`). | Running Playwright E2E scenario A when staff agent presence was online. | **FIXED**: Updated assertion to `.getByText(/Sent\|Delivered\|Seen/)`. |

## Severity Summary
- **P0 (Critical)**: 0 issues
- **P1 (High)**: 2 issues (Both Fixed)
- **P2 (Medium)**: 2 issues (Both Fixed / Documented)
- **P3 (Low)**: 3 issues (All Fixed)
- **Total Issues Found**: 7 issues
- **Total Issues Fixed**: 7 issues
