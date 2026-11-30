# Role Isolation Runtime Audit

Date: 2026-07-27
Project root: `/home/mithon-hossain/projects/supportops-ai`
Mode: focused role-specific dashboard isolation and session-switch stabilization

## Scope

This pass paused AI evaluation, approval UX expansion, analytics redesign, production hardening, and unrelated feature work. The focus was the manual runtime defect where a support-agent session could inherit previous administrator/supervisor dashboard state and issue forbidden staff-management requests such as `GET /assignments/agents`.

## Defects Addressed

| ID | Severity | Affected role | Issue | Root cause | Status |
| --- | --- | --- | --- | --- | --- |
| RI-001 | P1 | Support agent | Login could land a support agent on `/dashboard` via stale `next` or default login destination. | Login redirected to `next || /dashboard` before resolving the new user's role from `/auth/me`. | Fixed |
| RI-002 | P1 | Support agent | `/dashboard` could mount supervisor overview analytics before redirect. | Overview page redirected from an effect while analytics hooks existed in the same component tree. | Fixed |
| RI-003 | P1 | Support agent | Workspace could call `GET /assignments/agents`. | Workspace defaulted supervisor/admin checks to true when auth was not yet present and used the supervisor agent directory to build display names. | Fixed |
| RI-004 | P1 | Support agent | Role-restricted pages could reuse previous-role query cache. | React Query cache was cleared only on explicit logout, not every token/user/role identity change. | Fixed |
| RI-005 | P2 | Support agent/customer | Evaluation pages could mount admin endpoints when reached directly or after stale navigation. | Evaluation list/detail pages queried admin endpoints unconditionally. | Fixed |
| RI-006 | P2 | Support agent | Employees/workforce/SLA/memory/safety pages used allow-by-default role checks while user was unset. | Several pages used `user ? authorized : true`, which is unsafe during auth transitions. | Fixed |

## Fix Summary

- Login now stores the token, calls `/auth/me`, and chooses the landing route from the returned role.
- Role landing routes are:
  - `support_agent`: `/dashboard/tickets`
  - `supervisor`: `/dashboard`
  - `administrator`: `/dashboard`
  - `customer`: `/forbidden`
- Support-agent post-login `next` destinations are accepted only when they remain under `/dashboard/tickets`.
- Auth provider now cancels/removes authenticated React Query cache on token/user/role identity changes.
- Logout cancels queries, clears token state, clears query cache, and navigates to `/login`.
- Dashboard overview no longer mounts analytics hooks for support agents; it renders a safe redirecting state first.
- Workspace agent-directory and assignment-preview queries are supervisor/admin-only.
- Protected dashboard pages now deny by default when user/role is absent.
- Evaluation dataset/execution list and detail pages are administrator-gated before queries run.

## Automated Evidence

- Command: `npm run lint`
- Result: passed with 0 errors and 19 warnings.

- Command: `npm run typecheck`
- Result: passed; Next route types generated successfully.

- Command: `npm run test -- role-navigation.test.tsx role-isolation.test.tsx workspace-page.test.tsx auth-provider.test.tsx dashboard-contract.test.tsx evaluation-datasets-page.test.tsx evaluation-executions-page.test.tsx`
- Result: 7 test files passed, 37 tests passed, duration 5.05s.

Focused assertions added:

- Support-agent ticket filters remain under `/dashboard/tickets`, including Resolved at `/dashboard/tickets?status=resolved`.
- Support-agent `/dashboard` redirects to `/dashboard/tickets` without analytics calls.
- Support-agent workspace makes zero `/assignments/agents` calls.
- Existing admin evaluation page behavior still passes with administrator auth context.

## Not Yet Complete

- Same-browser live role switching has not been rerun in this pass.
- Dedicated Playwright role-isolation journeys have not been added yet.
- Full backend regression gate was not rerun in this pass.
- Full frontend unit suite, build, and E2E were not rerun after this role-isolation patch.

## Current Status

Role-isolation code and focused unit coverage are improved, but the full completion gate is not closed until same-browser live verification, dedicated Playwright role-isolation coverage, and full backend/frontend regression gates pass.

## Addendum: Token Replacement and Identity Diagnostics

Date: 2026-07-27

Additional defects addressed:

| ID | Severity | Affected role | Issue | Root cause | Status |
| --- | --- | --- | --- | --- | --- |
| RI-007 | P1 | All staff roles | Same-tab token changes were not observable by `AuthProvider`. | `tokenStore` wrote localStorage only; React state was not updated unless the app re-rendered for another reason. | Fixed |
| RI-008 | P1 | Multi-tab staff sessions | A previous-role tab could continue operating after another tab replaced the shared staff token. | No `storage` event listener or shared-session policy enforcement existed for `supportops.staff.session`. | Fixed in frontend session layer; live multi-tab gate still open |
| RI-009 | P1 | Support agent | Cross-tab replacement could miss support-agent route correction if the previous identity ref was not initialized yet. | Role landing was enforced only on detected identity differences, not every confirmed `/auth/me` result. | Fixed |
| RI-010 | P2 | Local diagnostics | Runtime logs could not show which authenticated role/token fingerprint caused unexpected protected requests. | Backend auth dependency did not attach the authenticated user to request state and no safe opt-in auth diagnostics existed. | Fixed behind `AUTH_DIAGNOSTICS_ENABLED=true` in development/test |

Implementation details:

- `tokenStore.set()` and `tokenStore.clear()` now emit `supportops:staff-session-changed` for same-tab session replacement.
- `AuthProvider` now stores the staff token in React state, listens for same-tab and cross-tab staff-session changes, cancels/removes authenticated queries on token replacement, and resets the previous identity tracker.
- `AuthProvider` now validates the current dashboard path against the confirmed role on every `/auth/me` result; support agents are routed to `/dashboard/tickets` even when the identity-change ref was not previously established.
- Backend `get_current_user()` attaches the authenticated user to `request.state`.
- Backend middleware adds `x-request-id` and, only when `AUTH_DIAGNOSTICS_ENABLED=true` and `ENVIRONMENT` is `development` or `test`, logs method, path, status, request id, user id/email/role, and a short SHA-256 token fingerprint. Raw tokens, passwords, and claim tokens are not logged.

Additional automated evidence:

- Backend command: `source .venv/bin/activate && export DEBUG=false && python -m compileall app tests && ruff check .`
- Backend result: compileall passed; Ruff passed with 0 issues.
- Frontend command: `npm run lint`
- Frontend result: passed with 0 errors and 19 existing warnings.
- Frontend command: `npm run typecheck`
- Frontend result: passed; Next route types generated successfully.
- Frontend command: `npm run test -- auth-provider.test.tsx api-client.test.ts role-navigation.test.tsx role-isolation.test.tsx workspace-page.test.tsx`
- Frontend result: 5 test files passed, 30 tests passed, duration 3.30s.

New focused assertions:

- Replacing an admin token with a support-agent token from a cross-tab storage event clears previous protected analytics cache.
- The replaced support-agent session routes to `/dashboard/tickets`.
- Staff token replacement and clearing emit the same-tab session-change event.

Still open:

- Same-browser live role switching with `AUTH_DIAGNOSTICS_ENABLED=true`.
- Multi-tab live role switching with backend token-fingerprint evidence.
- Dedicated Playwright role-isolation journeys.
- Full backend pytest suite.
- Full frontend Vitest suite, build, and E2E.
