# Current Runtime Issue Inventory

Date: 2026-07-27
Project root: `/home/mithon-hossain/projects/supportops-ai`
Mode: recovery audit and priority fixes, no feature work

## Summary

Total issues audited: 24.

- P0: 3
- P1: 9
- P2: 11
- P3: 1

## Issue Inventory

| ID | Severity | Issue | Evidence / Reproduction | Root Cause | Status |
| --- | --- | --- | --- | --- | --- |
| R-001 | P0 | Frontend queue page type/runtime crash | `npm run typecheck` failed in `frontend/src/app/dashboard/queues/page.tsx` with query-object property errors. | `useQuery()` result was destructured into `queues` array, then later treated as a query object; role check used nonexistent `support_supervisor`. | Fixed |
| R-002 | P0 | Frontend SSE hook lint/runtime risk | `npm run lint` failed in `frontend/src/hooks/use-ticket-events.ts` on synchronous state update in effect. | `setIsConnected(false)` was called directly during effect setup paths. | Fixed |
| R-003 | P0 | Frontend assignment/customer-intake type failures | `npm run typecheck` failed across ticket assignment preview and support intake message additions. | Optional assignment fields were not guarded; chat message literals widened `sender` to string. | Fixed |
| R-004 | P1 | Workspace endpoint async lazy-load risk / MissingGreenlet | Static evidence: `backend/app/services/workspace.py` dereferenced `m.sender.full_name`; focused backend test could not reach endpoint because DB was unavailable. | Workspace mapper could touch lazy relationship data outside an async greenlet if sender was not eagerly loaded. | Fixed in mapper; live endpoint verification blocked by DB |
| R-005 | P1 | Backend static gate failures | `ruff check .` failed with undefined `Any`, unused import, unused variables, and unused test variable. | Residual implementation/test edits left lint-blocking symbols. | Fixed |
| R-006 | P1 | Customer/staff sender parity regression | Focused `shared-chat.test.tsx` failed: expected staff author `Refund Supervisor`, rendered `Support Agent`. | Conversation adapter only looked at `sender_user_id`, while some raw staff events still use `sender_id`. | Fixed |
| R-007 | P1 | Customer realtime test drift | Focused customer portal test failed with unhandled SSE/presence/typing requests and missing read receipt count. | Test fixture did not mock new realtime endpoints and still returned old `sender_kind` shape. | Fixed |
| R-008 | P2 | Protected staff queries test contract drift | Full frontend test failed in ticket list because query never fired. | Tests mocked only `user`, while production query gating correctly requires `status` and `token`. | Fixed in tests |
| R-009 | P2 | Workforce page app-router test crash | Full frontend test failed: `invariant expected app router to be mounted`. | Workforce page uses `useRouter`; test did not mock `next/navigation`. | Fixed in tests |
| R-010 | P2 | Customer heartbeat/SSE terminal handling | Handoff reported repeated `404`/`401`; static hook only stopped SSE on `401`. | SSE loop did not treat `404` as terminal. | Fixed for SSE; heartbeat already stops on `401`/`404` |
| R-011 | P3 | Local service/runtime blocker | Initial `pg_isready -h localhost -p 5432 -U supportops -d supportops_db` returned `no response`; `docker compose ps` failed with Podman static-dir mismatch between `snap/code/249` and `snap/code/253`. | Snap VS Code environment variables pointed Podman at a different static storage directory than the existing container metadata. | Fixed by unsetting Snap variables and using the real home/XDG paths; volumes preserved |
| R-012 | P1 | Simulation assignment regression | Full backend suite failed `tests/integration/test_simulations.py::test_full_simulation_run` with `ResourceConflictError: Agent can have a maximum of 3 active specialties.` | Assignment target validation reused the max-active-specialties check even when assigning through an already-active membership. | Fixed |
| R-013 | P1 | Support-request idempotency assertion drift | Full backend suite failed `tests/integration/test_support_requests.py::test_support_request_is_idempotent_by_header`; message count increased by 2 instead of legacy +1. | Test assumed one persisted message, but the current product contract persists intake email and visible answers in canonical message history. | Fixed in test to assert no duplicate workflow graph and exactly one idempotency-key message |
| R-014 | P2 | Customer-agent E2E sender contract drift | First live E2E rerun failed Scenario A because assertion read stale `sender_kind`. | Backend/frontend message contract now uses canonical `sender_type`. | Fixed in E2E test |
| R-015 | P1 | Attachment upload returned 404 in local runtime | Live browser/server evidence showed `POST /api/v1/storage/upload` returning 404 while backend OpenAPI exposes `/storage/upload`. | `ChatComposer` bypassed the central API client and used a stale default base URL ending in `/api/v1`. | Fixed by routing uploads through `uploadFile()` with canonical API base and `POST /storage/upload`; live customer and staff uploads returned 201 |
| R-016 | P2 | Staff response attachments did not persist | Live workflow could upload a staff attachment but sending a response did not attach it to the persisted message. | Workspace submit handler ignored composer attachments and backend response-draft send schema/service had no attachment payload. | Fixed by passing composer attachments through `sendResponseDraft()` and persisting them via `MessageRepository.create()`; backend regression added |
| R-017 | P2 | Support-agent navigation exposed supervisor-only Memory analytics | Manual support-agent navigation produced `/analytics/memory` 403. | Sidebar displayed Knowledge as an active link for support agents even though Memory analytics requires supervisor/admin. | Fixed by disabling the support-agent sidebar entry with explanatory text; live auth-switch probe produced 0 memory requests |
| R-018 | P2 | Staff realtime could keep retrying after terminal auth/visibility loss | Handoff and live logs showed stale staff realtime calls after auth/role changes. | `useTicketEvents()` only treated 401/404 as terminal in some paths and did not reset/rebuild around token changes consistently. | Fixed by including token in realtime effect dependencies and treating 403 as terminal for SSE and heartbeat |
| R-019 | P2 | Staff read receipts duplicated across workspace refetches | Live server logs showed repeated read-receipt posts for the same message IDs. | Workspace effects sent read receipts on every refetch/rerender without a per-message guard. | Fixed with a ticket/user-scoped acknowledged receipt set and unit coverage |
| R-020 | P2 | Support intake could double-submit backend support requests | Manual interaction risk: repeated clicking before mutation completion could dispatch duplicate support-request calls. | The public support CTA was not disabled for every in-flight/submitted/handoff state. | Fixed by disabling and short-circuiting submit while pending, submitted, handoff, or result states exist |
| R-021 | P2 | Workspace composer and contrast defects under live viewport checks | Visual review showed fixed-height chat regions could clip the composer; legacy token names produced weak/undefined contrast in some components. | Chat shell/history used fixed heights and components referenced legacy CSS variables not mapped by the redesigned token system. | Fixed with flexible chat layout, compatibility token aliases, and top-nav color corrections; live checks showed 0px overflow and strong contrast samples |
| R-022 | P1 | Role-specific dashboard isolation leak after same-browser account switching | Manual runtime showed support-agent sessions could call `GET /assignments/agents -> 403 Forbidden` and ticket-filter navigation could expose stale supervisor/admin dashboard surfaces after role switches. | Login trusted stale `next` before resolving the new role; `/dashboard` mounted analytics before redirect; several pages allowed by default while auth was unresolved; React Query role-bound cache was not cleared on every identity change. | Focused fix applied; full live and E2E role-isolation gates still open |
| R-023 | P1 | Staff token replacement was not authoritative across same-tab and cross-tab flows | Same-tab `tokenStore` writes did not notify `AuthProvider`, and other tabs did not react to `supportops.staff.session` replacement. | The staff session source of truth lived in localStorage without an in-memory state bridge, custom same-tab event, or browser `storage` event listener. | Fixed with session-change events, stateful token sync, protected-query cache removal, and focused tests; live multi-tab evidence still open |
| R-024 | P2 | Protected request identity tracing was unavailable during role-isolation debugging | Unexpected protected requests could not be tied to a user role or token fingerprint from backend logs. | Auth dependency returned the user but did not attach it to request state; no opt-in structured auth diagnostics existed. | Fixed behind `AUTH_DIAGNOSTICS_ENABLED=true` for development/test only |

## Fix Order Applied

1. Frontend P0 static/runtime blockers.
2. Backend Ruff blockers.
3. Workspace lazy sender mapping risk.
4. Shared chat sender and realtime test contract drift.
5. Full frontend suite regressions caused by stale test auth/router mocks.
6. Service health repair and backend live-test rerun.
7. Full backend regression fixes for assignment and support-request idempotency assertions.
8. Customer-agent E2E sender contract assertion update.
9. Attachment upload/storage route repair and response-draft attachment persistence.
10. Realtime terminal handling, read-receipt de-duplication, support-agent analytics navigation guard, submit guard, and workspace visual corrections.
11. Role-specific dashboard isolation, post-login role landing, identity-change query cache clearing, and protected-query deny-by-default guards.
12. Authoritative staff token replacement, same-tab/cross-tab session synchronization, and opt-in backend authenticated-request diagnostics.

## Verification

- `frontend`: `npm run lint` passed with 0 errors and 22 warnings.
- `frontend`: `npm run typecheck` passed.
- `frontend`: focused regression passed, 4 files and 39 tests.
- `frontend`: full Vitest passed, 21 files and 94 tests.
- `frontend`: `npm run build` passed, 22 static routes generated.
- `frontend`: `npm run test:e2e -- --reporter=line` passed, 14 tests.
- `backend`: `python -m compileall app tests` passed.
- `backend`: `ruff check .` passed.
- `backend`: focused DB-backed pytest passed, 21 tests.
- `backend`: full pytest passed, 354 tests.
- `services`: PostgreSQL health returned `/var/run/postgresql:5432 - accepting connections`; Redis health returned `PONG`.

## Live Acceptance Gate

Complete for this local recovery pass.

- Live workspace endpoint:
  - Ticket ID: `76f695e3-04bf-4438-82da-5c8ad60e2de7`
  - Result: `GET /tickets/{ticket_id}/workspace` returned HTTP 200.
  - Evidence: server output recorded the workspace request as `200 OK`; no `sqlalchemy.exc.MissingGreenlet` appeared.
  - Sender and attachment serialization: response included `sender_user_id`, `sender_name`, and one attachment from eagerly loaded/preloaded state.
- Live attachment flow:
  - Customer and staff uploads both used `POST /storage/upload` and returned HTTP 201.
  - Customer key `109cd39b-f55f-4bcd-9b70-8e0a992bdf45.png` and staff key `89b9b0e7-71af-47b7-a09f-d22e67f130a8.png` both downloaded with HTTP 200 after backend restart.
  - Unauthorized cross-customer download returned HTTP 403.
- Live customer-agent E2E:
  - Command: `npm run test:e2e -- --reporter=line`
  - Result: 14 passed in 59.5s.
  - Covered: intake persistence, agent login/ticket visibility, bidirectional messages, sender identity contract, customer visibility filtering for internal notes, resolved/closed follow-up behavior, and chatbot intake flow.
- Live auth-switch and duplicate request checks:
  - Support-agent Knowledge/Memory entry is disabled and generated 0 `/analytics/memory` requests.
  - Staff read receipts are de-duplicated by message ID across workspace refetches.
  - Public support CTA is disabled/guarded while a submit is already pending or completed.
- Live visual acceptance:
  - Ticket ID: `76f695e3-04bf-4438-82da-5c8ad60e2de7`
  - Result: no page-level horizontal overflow on desktop, mobile, dark mode, or 125% zoom workspace checks; no frontend `ReferenceError` was detected.
  - Contrast samples: staff label 15.47, role label 4.56, AI bubble 16.68, composer text 16.68.

## Role Isolation Focused Evidence

- `frontend`: `npm run lint` passed with 0 errors and 19 warnings.
- `frontend`: `npm run typecheck` passed.
- `frontend`: focused role-isolation regression passed, 7 files and 37 tests.
- `frontend`: token replacement focused regression passed, 5 files and 30 tests.
- `backend`: `python -m compileall app tests` passed using `backend/.venv`.
- `backend`: `ruff check .` passed using `backend/.venv`.
- Added audit artifact: `audits/role-isolation-runtime-audit.md`.
- Remaining: same-browser live role switching, dedicated Playwright role-isolation journeys, full backend suite, full frontend suite, build, and E2E must still be rerun before marking this pass complete.
