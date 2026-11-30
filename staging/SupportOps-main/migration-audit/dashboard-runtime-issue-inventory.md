# Dashboard Runtime Issue Inventory

Date: July 25, 2026
Scope: dashboard audit and blocker fixes before Pass 6

| Issue ID | Severity | Page | Request/control | Status | User impact | Root cause | Fix | Verification |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| DASH-001 | P1 | `/dashboard/employees` | `GET /agents` | Verified fixed | Employees page showed unable-to-load state | Frontend called non-registered top-level `/agents` route | `useAgents` now calls `/assignments/agents` | Live Playwright: `/assignments/agents` returned 200, `/agents` count 0; screenshot `employees-1440x900.png`; `npm run test` passed |
| DASH-002 | P1 | `/dashboard/queues` | `GET /agents` dependency | Verified fixed | Queue agent membership counts could be unavailable or misleading | Queues reused broken `useAgents` hook | Shared hook endpoint fixed | Live Playwright: queues loaded `/assignments/agents` 200 and `/analytics/queues` 200; screenshot `queues-specialties-1440x900.png` |
| DASH-003 | P2 | `/dashboard/queues` | employee membership failure | Verified fixed | Failed dependent data could be confused with zero agents | Page blocked or computed empty count when agents were absent | Agent-count fields show `Unavailable` if employee query fails | Live Playwright: simulated retry used 2 calls; normal page showed real counts; `refund_review` expected total 144, primary 0, secondary 144, fallback 0 |
| DASH-004 | P1 | `/dashboard` | required analytics error handling | Verified fixed | Tickets/SLA failure could leave no useful page state | Only overview errors were handled explicitly | Added grouped required loading/error handling | Live Playwright: all dashboard analytics returned 200; overview screenshot has no loading skeletons |
| DASH-005 | P2 | Admin sidebar | `/dashboard/roles`, `/dashboard/capacity`, `/dashboard/analytics`, `/dashboard/settings` | Verified fixed | Users could navigate into 404 pages | Prototype nav linked routes not implemented in app tree | Disabled unsupported links with `Soon` label | Live Playwright clicked enabled Overview, Employees, Queues; no 404; disabled routes visibly marked Soon |
| DASH-006 | P2 | Sidebar/top nav | tenant, plan, seat count, AI count, notification badge | Verified fixed | Prototype data looked like production state | Hardcoded SaaS demo values | Removed or disabled unsupported placeholder state | Live Playwright placeholder checks all false: Acme, Enterprise plan, seats, AI specialists, fake notification count |
| DASH-007 | P3 | Top nav | global search | Verified fixed | Search input implied working cross-dashboard search | No search backend or handler wired | Disabled input and labeled unavailable for this slice | Screenshots show `Search unavailable in this slice`; no interactive false promise |
| DASH-008 | P2 | `/login` | `POST /auth/login` | Verified fixed | Needs clean inline error only | Invalid credentials needed live verification | Existing form posts OAuth2 username/password and catches `ApiError` | Live Playwright: invalid login returned 401 and inline `Incorrect email or password.`; screenshot `login-invalid-credentials.png` |
| DASH-009 | P2 | Auth provider | `GET /auth/me` | Verified acceptable | Repeated session checks can create noisy logs | Static audit shows stable key, `enabled: Boolean(token)`, `retry: false`; live route transitions trigger one auth check per page load/remount | No code change needed | Live Playwright: `/auth/me` returned 200 on authenticated page visits; no unbounded loop observed |

## Severity Counts

- P0: 0
- P1: 3
- P2: 5
- P3: 1

## Runtime Verification Status

Live backend/browser verification completed on July 25, 2026.

Commands:

- `node ../migration-audit/live-dashboard-verification.mjs`: passed; captured all required screenshots and verified request behavior.
- `npm run api:types`: passed.
- `npm run lint`: passed with 15 warnings and 0 errors.
- `npm run typecheck`: passed.
- `npm run test`: passed; 18 files, 64 tests.
- `npm run build`: passed; 21 static pages generated.

Screenshots:

- `migration-audit/screenshots/dashboard-overview-1440x900.png`
- `migration-audit/screenshots/dashboard-overview-1366x768.png`
- `migration-audit/screenshots/employees-1440x900.png`
- `migration-audit/screenshots/queues-specialties-1440x900.png`
- `migration-audit/screenshots/login-invalid-credentials.png`
- `migration-audit/screenshots/dashboard-mobile-390x844.png`

Remaining risk:

- Local database contains accumulated test records, so live analytics values are real API values but not polished business-demo metrics.
