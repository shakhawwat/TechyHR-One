# SupportOps AI Project Status

## Last Updated
2026-08-23 21:35:00 +06.

## Current Phase
R1 multi-tenant foundation remediation is accepted on branch `feature/account-workspace-provisioning` at commit base `7880dd4968f74c801aa8b9fa2ec64223f300e59c`. Overall Product Phase 1 is NOT yet accepted because R2/R3/R4/R5 acceptance work remains. R2 has NOT started. Product Phase 2 has NOT started. Canonical current audit: `audits/CURRENT_PRODUCT_AUDIT.md`.

## R1 Multi-tenant Foundation Remediation — ACCEPTED
- Date: 2026-08-23.
- Scope: remediate the four R0/R0.1 P1 findings only; no Phase 2 work, commits, pushes, destructive cleanup, or broad production hardening.
- Resolved:
  - `SUP-P1-001`: workspace-slug addressed public support intake/evaluation routes resolve active tenants server-side before tenant-local customer/order/ticket work; legacy `/support/...` remains explicitly bound to `LEGACY_TENANT_ID`.
  - `SUP-P1-002`: customer/order uniqueness is tenant-local while preserving global `User` identity; the Alembic migration refuses conflicting data instead of rewriting rows.
  - `SUP-P1-003`: backend/frontend OpenAPI snapshots and frontend API types are regenerated with a deterministic OpenAPI drift guard.
  - `SUP-P1-004`: direct storage upload/download authorizes customer portal tokens through customer/ticket/conversation/tenant claims, propagates selected staff tenant, and enforces staff visibility by selected tenant plus role/assignment.
- Authoritative backend acceptance:
  - `python -m compileall app tests -q`: PASS;
  - `ruff check .`: PASS;
  - `pytest -q tests`: `609 passed, 2 warnings` in `1268.62s (0:21:08)`;
  - focused backend reconciliation: `49 passed, 2 warnings` in `52.89s`;
  - `alembic heads`: `f3a4b5c6d7e8 (head)`;
  - `alembic current`: `f3a4b5c6d7e8 (head)`;
  - PostgreSQL reachable / accepting connections;
  - R1 backend production regressions found during final reconciliation: `0`.
- Final backend reconciliation classification:
  - `14` backend failures were `STALE_TEST_AUTH_SETUP`;
  - `1` backend failure was `STALE_TEST_EXPECTATION`;
  - `0` real backend regressions were found.
- Authoritative frontend acceptance:
  - final Scenario A Playwright: `1 passed (21.4s)`;
  - focused Playwright: `10 passed (44.9s)`;
  - complete Playwright: `14 passed (46.5s)`;
  - `npm run api:types`: PASS;
  - `npm run lint`: PASS;
  - `npm run typecheck`: PASS;
  - `npm run test`: `32` files passed / `194` tests passed in `19.74s`;
  - `npm run build`: PASS;
  - `git diff --check`: PASS.
- Final frontend E2E reconciliation:
  - agent-runs stale tenant/auth E2E fixture corrected;
  - customer-agent Scenario A stale fixture/UI expectations corrected;
  - Playwright backend launcher made repository-relative;
  - no production behavior was weakened to make tests pass;
  - no production files were changed by final Scenario A closure.
- Current issue counts after R1 acceptance:
  - P0 open: 0;
  - P1 open: 0;
  - P1 acceptance-pending: 0;
  - P2: 5;
  - P3: 2;
  - Deferred production hardening: 5.
- R1 MULTI-TENANT FOUNDATION: ACCEPTED.
- OVERALL PRODUCT PHASE 1: NOT YET ACCEPTED.
- R2: NOT STARTED.
- PRODUCT PHASE 2: NOT STARTED.

## R0 Current Product Audit — Source Reconciliation
- Date: 2026-08-23.
- Branch: `feature/account-workspace-provisioning`.
- Commit: `7880dd4968f74c801aa8b9fa2ec64223f300e59c`.
- Product identity for go-forward presentation: **SupportOps by Supgent**.
- Scope: audit/reconciliation only; no Phase 2 work, business-logic changes, commits, pushes, destructive cleanup, or historical audit archival.
- Static verification observed:
  - backend venv: `/home/mithon-hossain/projects/SupportOps-account/backend/.venv/bin/python`;
  - backend `python -m compileall app tests`: passed;
  - backend `ruff check .`: passed;
  - `DEBUG=false alembic heads`: `e2f3a4b5c6d7 (head)`;
  - frontend `npm run lint`: passed;
  - frontend `npm run typecheck`: passed;
  - frontend `npm run build`: passed;
  - `git diff --check`: passed.
- Current issue counts from R0:
  - P0: 0;
  - P1: 3;
  - P2: 4;
  - P3: 2;
  - Deferred production hardening: 5.
- Confirmed top remediation target: tenant-addressed public support intake, tenant-local customer/order identifier constraints, and generated OpenAPI snapshot drift.
- Preserved pre-existing working-tree items:
  - `backend/.env.example` remains modified;
  - `backend/..env.swp` remains untracked.

## R0.1 Canonical Audit Correction — Storage/Auth + Omission Check
- Date: 2026-08-23.
- Scope: audit correction only; no production code changes, no R1 implementation, no Phase 2 work, no commits, and no pushes.
- Canonical correction:
  - added `SUP-P1-004` for customer/staff storage authorization and tenant propagation mismatch;
  - added `SUP-P2-005` for missing immutable employee/invitation lifecycle audit events;
  - confirmed `SUP-P2-002` remains open because no Firebase password reset equivalent was found in frontend source;
  - confirmed no persistent workspace switcher was found beyond the multi-membership active-workspace selection gate.
- Revised current issue counts:
  - P0: 0;
  - P1: 4;
  - P2: 5;
  - P3: 2;
  - Deferred production hardening: 5.

## Phase 1 Final Product Acceptance Closure — Company Owner Signup Bootstrap
- Date: 2026-08-22.
- Branch: `feature/account-workspace-provisioning`.
- Scope: close the first company-owner product gap discovered during final acceptance tracing: public owner account creation existed only for invitation acceptance, while `/workspaces` required an already-resolved SupportOps user. Phase 2, production hardening, commits, pushes, long suites, persistent servers, and real provider calls were not performed.
- Source-grounded finding before remediation:
  - Firebase sign-in and verification existed in `frontend/src/app/login/page.tsx`;
  - Firebase account creation existed only in `frontend/src/app/invite/accept/page.tsx`;
  - backend Firebase identity resolution linked verified Firebase tokens only to existing SupportOps users;
  - zero-workspace onboarding and `/workspaces` were implemented, but a fresh company owner had no public path to create the initial global SupportOps identity.
- Remediation:
  - added `POST /auth/firebase/bootstrap` to create/link a verified Firebase owner identity as a global SupportOps `User` with `role=customer`, `identity_kind=staff`, `auth_provider=firebase`, no password login, and zero tenant memberships;
  - the bootstrap endpoint rejects missing/unverified Firebase email and does not create `TenantMembership`, `PlatformAccess`, or `SupportAgentProfile`;
  - added `/signup` company-owner page with Firebase account creation, email verification, no staff-role picker, backend bootstrap, tenant-membership refresh, and zero-workspace routing to `/onboarding/workspace`;
  - added a login-page link for new company owners;
  - existing `/workspaces` remains responsible for atomically creating the Tenant, active creator Administrator `TenantMembership`, and baseline queue.
- Observed focused verification:
  - backend Ruff on touched auth/schema/Firebase test files: passed;
  - backend compile on touched auth/schema/Firebase test files: passed;
  - focused frontend tests `npm test -- signup-page.test.tsx login-page.test.tsx workspace-onboarding.test.tsx invitation-acceptance.test.tsx tickets-page.test.tsx`: `5 passed` files / `32 passed` tests;
  - direct ESLint on touched owner-signup frontend files/tests: passed;
  - frontend `npm run typecheck`: passed.
- Verification blocked in this Codex environment:
  - `DEBUG=false pytest -q tests/integration/test_firebase_auth.py` exited before running tests because PostgreSQL was unreachable while verifying the T1 schema.
- Phase 1 status: IMPLEMENTED / FINAL ACCEPTANCE PENDING.

## Phase 1 Final Blocker Remediation — Support Agent Post-Invitation Dashboard Handoff
- Date: 2026-08-22.
- Branch: `feature/account-workspace-provisioning`.
- Scope: trace the successful Support Agent invitation exchange through membership discovery, tenant context, role-aware routing, and Support Agent dashboard rendering; distinguish broken dashboard behavior from valid zero-ticket empty state; preserve live email acceptance as pending. Phase 2, production hardening, commits, pushes, long suites, and persistent servers were not performed.
- Source-grounded flow:
  - `POST /staff/invitations/exchange` returns `user_id`, `tenant_id`, `membership_id`, `role`, and `invitation_id`;
  - `frontend/src/app/invite/accept/page.tsx` refreshes `/auth/me`, `/auth/tenant-memberships`, selects `exchange.tenant_id`, refreshes `/auth/tenant-context` with `X-Tenant-ID`, and redirects via `roleLandingPath(tenantContext.role)`;
  - `frontend/src/providers/auth-provider.tsx` resolves active role from `/auth/tenant-context`, not global `User.role`;
  - `support_agent` canonical route is `/dashboard/tickets`;
  - `frontend/src/components/layout/role-aware-sidebar.tsx` exposes the Support Agent "My Work" navigation only.
- Remediation:
  - Support Agent ticket inbox now renders an explicit valid empty state: `No assigned tickets yet`, explaining that assigned/queue-available tickets will appear automatically;
  - filtered Support Agent views now render `No tickets match this agent view`, clarifying that the workspace is active while the filtered result set is empty;
  - invitation success button now uses the resolved tenant role landing path instead of hardcoding `/dashboard/tickets`.
- Observed focused verification:
  - `npm test -- tickets-page.test.tsx invitation-acceptance.test.tsx`: `2 passed` files / `18 passed` tests;
  - direct ESLint on touched frontend files/tests: passed;
  - backend email/config compile, Ruff, and non-DB unit test still pass;
  - `git diff --check`: passed.
- Classification:
  - observed post-exchange backend/API flow returned 200s and no 403/404/500;
  - no evidence of tenant role, tenant context, or support-agent route failure was found in source;
  - remediation treats the observed Support Agent dashboard issue as a valid empty-state/product-clarity blocker, not as a permission broadening opportunity.

## Phase 1 Final Blocker Remediation — Live Staff Invitation Email Operationalization
- Date: 2026-08-22.
- Branch: `feature/account-workspace-provisioning`.
- Scope: verify backend settings loading, verify Resend delivery wiring, correct invitation accept URL construction for frontend-origin `STAFF_INVITATION_URL_BASE`, document safe local Resend configuration, and preserve Phase 1 final acceptance pending until live email evidence exists. Phase 2, production hardening, commits, pushes, real provider calls, and persistent servers were not performed.
- Configuration loading evidence:
  - backend uses `pydantic-settings` `BaseSettings` with `SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", case_sensitive=False, extra="ignore")`;
  - `settings = get_settings()` is `lru_cache` cached at import/startup, so backend restart is required after `.env` changes;
  - `backend/.env` is ignored by Git via `.gitignore`;
  - safe settings probe with `DEBUG=false` showed `backend_env_exists: True`, `provider: copy_link`, `url_base: http://localhost:3000`, `resend_key: NOT SET`, `from: NOT SET`, `timeout: 10.0`;
  - the same probe without overriding `DEBUG` failed because local `.env` contains an invalid boolean value for `DEBUG`; local runtime config should use `DEBUG=false` or `DEBUG=true`, not `release`.
- Code/config defect fixed:
  - `STAFF_INVITATION_URL_BASE` is now documented/defaulted as the frontend origin, for example `http://localhost:3000`;
  - invitation delivery now builds links as `<STAFF_INVITATION_URL_BASE>/invite/accept?token=...`;
  - the URL builder remains backward-compatible with the older full `/invite/accept` configured value;
  - invitation email HTML now escapes user-controlled workspace/inviter/link fields before rendering.
- Observed focused verification:
  - backend compile on touched email/config test files: passed;
  - backend Ruff on touched email/config test files: passed;
  - `DEBUG=false pytest -q tests/test_staff_invitation_delivery.py`: `3 passed in 0.01s`.
- Live email acceptance:
  - not performed by Codex;
  - no real Resend network call was made;
  - Phase 1 remains pending until the user configures local provider settings, restarts backend, observes `delivery_status=sent`, receives an actual email, and verifies invitee onboarding end to end.

## Phase 1 Final Product Polish — Invitation Delivery + Acceptance UX
- Date: 2026-08-22.
- Branch: `feature/account-workspace-provisioning`.
- Scope: staff invitation delivery clarity, optional Resend email-provider abstraction, deterministic copy-link fallback, state-aware invitation actions, invite acceptance preview/wrong-account/success UX, OpenAPI/frontend type sync, and focused tests. Phase 2, production hardening, commits, and pushes were not performed.
- Backend implemented:
  - added `POST /staff/invitations/preview` as a safe unauthenticated preview contract exposing invited email, workspace name, role, and expiry for valid pending invitations;
  - expanded staff invitation delivery from copy-link only to a provider abstraction with `copy_link` default and optional `resend` provider;
  - Resend delivery uses backend-private `RESEND_API_KEY`/`EMAIL_FROM`, records truthful `sent`/`failed`/`copy_link` delivery state, and keeps the returned plaintext token limited to create/resend API responses;
  - resend/reissue still creates a fresh token hash and invalidates the previous link;
  - revoke/resend now reuse the same tenant-local invitation authority matrix as create, so Supervisors can act only on Support Agent invitations while Administrators retain full staff-role invitation authority.
- Frontend implemented:
  - employee invite creation/resend banners now show friendly delivery state, invited email/role, copy-link fallback, and “Copy new invitation link” messaging after resend;
  - invitation table maps raw delivery/status values to friendly labels and uses state-aware actions for pending, accepted, revoked, and expired invitations;
  - Supervisor invitation controls expose only Support Agent invitation choices and Support Agent users do not see invitation controls;
  - invite form keeps Email + Role as the basic required fields and moves support-agent queue/capacity/skill/responsibility setup into Advanced setup with defaults;
  - invite acceptance page previews workspace/role/invited email/expiry before authentication, gives explicit wrong-Firebase-email guidance with a sign-out action, and shows joined-workspace/role success copy.
- Contract/config docs:
  - regenerated `backend/openapi.json`;
  - regenerated `frontend/openapi.json`;
  - regenerated `frontend/src/types/api.generated.ts`;
  - documented `STAFF_INVITATION_EMAIL_PROVIDER`, `RESEND_API_KEY`, `EMAIL_FROM`, `EMAIL_TIMEOUT_SECONDS`, and `STAFF_INVITATION_URL_BASE`.
- Observed focused verification in this Codex environment:
  - venv path: `/home/mithon-hossain/projects/SupportOps-account/backend/.venv/bin/python`;
  - pytest path: `/home/mithon-hossain/projects/SupportOps-account/backend/.venv/bin/pytest`;
  - backend compile on touched invitation/config/test files: passed;
  - backend Ruff on touched invitation/config/test files: passed;
  - direct frontend ESLint on touched invitation/employee files and focused tests: passed;
  - `git diff --check`: passed;
  - `npm test -- employees-page.test.tsx invitation-acceptance.test.tsx`: `2 passed` files / `20 passed` tests.
- Verification blocked in this Codex environment:
  - `DEBUG=false pytest -q tests/integration/test_staff_invitations.py` exited before running tests because PostgreSQL was unreachable while verifying the T1 schema.
- Preserved constraints:
  - production `/employees` pagination was not weakened;
  - tenant authority remains based on active `TenantMembership.role` and was tightened for invitation revoke/resend;
  - pre-existing `frontend/package.json` and `frontend/package-lock.json` Firebase changes were not touched in this polish pass.
- Phase 1 final acceptance status: local implementation/static/frontend-focused verification complete; manual database-backed and full acceptance gates remain pending.

## Phase 1D Customer Identity / Provider Cleanup + Final Acceptance Prep
- Date: 2026-08-22.
- Branch: `feature/account-workspace-provisioning`.
- Scope: explicit customer identity/provider semantics, portal-only support-intake customer creation, customer/staff token authority separation, focused Phase 1D identity regressions, OpenAPI/type sync, and Phase 1 final manual acceptance preparation. Phase 2 Conversation Orchestrator, rich messaging, policy engine, dynamic routing, automation/outbox, billing/subscriptions, production hardening, commits, and pushes were not performed.
- Customer identity model discovered:
  - `Customer` remains linked to `User` by `customers.user_id`;
  - `CustomerPortalClaim` remains one-time, ticket/customer/conversation scoped, and exchanges to a customer bearer token;
  - support intake previously created missing customer users through `UserService.create_user()` because `users.hashed_password` was non-null and `UserCreate` required a password.
- Phase 1D implemented:
  - added explicit `User.identity_kind`, `User.auth_provider`, and `User.password_login_enabled`;
  - added Alembic revision `e2f3a4b5c6d7_phase_1d_customer_identity_provider.py`, revising `d0e1f2a3b4c5`;
  - made `users.hashed_password` nullable so portal-only customer identities do not need fake random passwords;
  - added `UserService.create_portal_customer_user()` for support-intake-created customers, with `identity_kind=customer`, `auth_provider=customer_portal`, `password_login_enabled=false`, and no legacy tenant membership creation;
  - kept legacy `/users` compatibility-created customers password-login-enabled to avoid breaking existing admin/test tooling;
  - password login now fails generically when `password_login_enabled=false` or no password hash exists;
  - portal claim exchange validates explicit customer identity semantics and issues tokens with `auth_scope=customer_portal`;
  - tenant-scoped authorization and workspace creation reject `customer_portal` tokens, preventing customer portal sessions from becoming staff sessions even if the same global identity later gains a tenant membership;
  - `/auth/tenant-memberships` rejects customer portal tokens instead of exposing staff tenant handoff state;
  - `UserRead` exposes the identity/provider metadata so account/auth contracts reflect the model.
- Migration/backfill semantics:
  - existing customer users with customer profiles and no Firebase UID are backfilled to `auth_provider=customer_portal` and `password_login_enabled=false`;
  - Firebase-linked users are backfilled to `auth_provider=firebase`;
  - other existing users remain `auth_provider=legacy_password` with password login enabled;
  - active platform admins are marked `identity_kind=platform`; non-customer staff roles are marked `identity_kind=staff`; customer roles are marked `identity_kind=customer`;
  - no destructive rewrite of existing IDs, customers, tickets, orders, portal claims, Firebase UIDs, or memberships is performed.
- Focused regression source added:
  - `backend/tests/integration/test_customer_identity.py` verifies portal-only support-intake customer identity, disabled password login, portal claim exchange/customer ticket access, staff API rejection, workspace creation rejection, and same-identity customer/staff collision safety.
- Contract sync:
  - regenerated `backend/openapi.json`;
  - regenerated `frontend/openapi.json`;
  - regenerated `frontend/src/types/api.generated.ts`.
- Observed focused verification in this Codex environment:
  - venv path: `/home/mithon-hossain/projects/SupportOps-account/backend/.venv/bin/python`;
  - pytest path: `/home/mithon-hossain/projects/SupportOps-account/backend/.venv/bin/pytest`;
  - `DEBUG=false alembic heads`: `e2f3a4b5c6d7 (head)`;
  - backend compile on touched Phase 1D files: passed;
  - backend Ruff on touched Phase 1D files and migration: passed;
  - frontend `npm run api:types`: passed.
- Verification blocked in this Codex environment:
  - `DEBUG=false pytest -q tests/integration/test_customer_identity.py` exited before running tests because PostgreSQL was unreachable while verifying the T1 schema.
- Remaining Phase 1 blocking acceptance items:
  - user must apply/run the Phase 1D migration and run focused/manual database-backed acceptance gates.
- Remaining production-hardening debt, not blocking Phase 1 product completion:
  - browser token/localStorage hardening;
  - production email/SMS provider;
  - rate limiting/observability/secret-management hardening;
  - customer message history pagination and stronger concurrent customer follow-up idempotency.
- Phase 1 status: IMPLEMENTED / MANUAL FULL ACCEPTANCE PENDING.
- Exact next phase after successful user acceptance: Phase 2 — Conversation Orchestrator & Structured Conversation State.

## Phase 1C Acceptance Remediation + Targeted Login/Support Team Performance
- Date: 2026-08-22.
- Branch: `feature/account-workspace-provisioning`.
- Venv verification before backend commands:
  - `which python`: `/home/mithon-hossain/projects/SupportOps-account/backend/.venv/bin/python`;
  - `which pytest`: `/home/mithon-hossain/projects/SupportOps-account/backend/.venv/bin/pytest`;
  - `sys.executable`: `/home/mithon-hossain/projects/SupportOps-account/backend/.venv/bin/python`.
- Workspace auth classification:
  - classification: test fixture defect, not a proven production `/workspaces` auth defect;
  - evidence: `client` fixture is built from the same `anonymous_client` fixture object and mutates `anonymous_client.headers` with an Authorization bearer token, so a test requesting both fixtures receives the same authenticated `SyncASGIClient`;
  - fix: workspace auth test now uses only `anonymous_client` for the unauthenticated request first, then explicitly logs in and sends headers for the privilege-injection request;
  - production route remains protected by `AuthenticatedUser` and was not weakened.
- Workspace onboarding acceptance remediation:
  - removed invalid `SupportAgentProfile.is_active` reference from derived onboarding state;
  - workspace creation now assembles onboarding response before commit and rolls back on unexpected response-assembly errors;
  - focused workspace onboarding tests now use unique workspace names/slugs to avoid rerun contamination from rows committed during the failed run.
- Privilege-injection coverage now rejects extra client-controlled fields including `tenant_id`, `administrator_user_id`, `owner_user_id`, `role`, `membership_role`, `platform_access`, `platform_access_role`, and `platform_admin`.
- Login/bootstrap performance finding:
  - previous login page sequence after Firebase token: `/auth/me` -> `/auth/tenant-memberships` -> optional `/auth/tenant-context` -> redirect, then dashboard AuthProvider repeated `/auth/me`/membership/context bootstrap;
  - remediation removed the pre-redirect `/auth/me`; `/auth/tenant-memberships` still authenticates and resolves the SupportOps user before membership discovery, and AuthProvider still validates `/auth/me` before dashboard data renders.
- Support Team performance finding:
  - `/dashboard/employees` blocked the employee table on `/employees`, `/staff/invitations`, and `/assignments/queues`;
  - `/employees` was unpaginated, which is unsafe with persistent integration-test-created staff rows such as `Integration Test Administrator`;
  - remediation added tenant-scoped backend pagination/search for `/employees` with `page`, `page_size`, `total`, and `total_pages`;
  - employee service now loads memberships for the requested page, then batches profiles, queue memberships, and workloads for that page only;
  - frontend now renders the employee table as soon as `/employees` resolves, while invitation history and queue metadata load independently.
- Contract sync:
  - regenerated `backend/openapi.json`;
  - copied to `frontend/openapi.json`;
  - regenerated `frontend/src/types/api.generated.ts`.
- Observed focused verification:
  - backend compile on touched files: passed;
  - backend Ruff on touched files: passed;
  - targeted frontend ESLint on touched files: passed;
  - `npm test -- login-page.test.tsx`: `1 passed` file / `6 passed` tests;
  - `npm test -- employees-page.test.tsx`: `1 passed` file / `4 passed` tests;
  - `npm test -- workspace-onboarding.test.tsx`: `1 passed` file / `5 passed` tests.
- Verification blocked in this Codex environment:
  - `DEBUG=false pytest -q tests/integration/test_workspace_onboarding.py` and `DEBUG=false pytest -q tests/integration/test_employees.py` both exited before running tests because PostgreSQL was unreachable while verifying the T1 schema.
- Phase 1C acceptance status: patched after user-supplied focused failure; manual database-backed rerun still pending.

## Phase 1C Workspace Owner Signup + Workspace Onboarding
- Date: 2026-08-22.
- Branch: `feature/account-workspace-provisioning`.
- Scope: authenticated workspace creation, transactional tenant provisioning, owner administrator membership, deterministic default queue bootstrap, derived tenant-scoped onboarding state, zero-workspace frontend journey, dashboard onboarding checklist, OpenAPI/frontend type sync, and focused tests. Phase 2, customer identity cleanup, policy engine, dynamic routing, production hardening, commits, and pushes were not performed.
- Backend implemented:
  - added `POST /workspaces` for authenticated SupportOps/Firebase-resolved users without requiring an existing tenant membership;
  - added `GET /onboarding` as a tenant-scoped derived state endpoint using existing `TenantAuthContext`;
  - workspace provisioning creates `Tenant`, exactly one active creator `TenantMembership.role=administrator`, and the deterministic `general_support` queue in one commit;
  - workspace creation does not grant `PlatformAccess`, does not mutate global `User.role`, does not create a `LEGACY_TENANT_ID` membership, and does not auto-create `SupportAgentProfile` for the owner;
  - slug generation handles optional clean slugs and same-name collisions with safe suffixes;
  - no new migration was required.
- Frontend implemented:
  - zero-workspace AuthProvider state now offers workspace creation instead of a sign-out-only dead end;
  - added `/onboarding/workspace` with validation, loading, error handling, backend provisioning, membership refresh, explicit tenant selection, tenant-context refresh, and dashboard handoff;
  - administrator dashboard renders a compact onboarding checklist from the single `/onboarding` read and links to existing Employees/Queues/Workforce setup surfaces.
- Contract sync:
  - regenerated `backend/openapi.json`;
  - copied to `frontend/openapi.json`;
  - regenerated `frontend/src/types/api.generated.ts`.
- Observed verification in this Codex environment:
  - `DEBUG=false alembic heads`: `d0e1f2a3b4c5 (head)`;
  - backend compile on touched files: passed;
  - backend Ruff on touched files: passed;
  - focused frontend test `npm test -- workspace-onboarding.test.tsx`: `1 passed` file / `5 passed` tests;
  - targeted frontend ESLint on touched files: passed.
- Verification blocked in this Codex environment:
  - `DEBUG=false pytest -q tests/integration/test_workspace_onboarding.py` exited before running tests because the configured PostgreSQL database was unreachable while verifying the T1 schema.
- User-supplied database-backed follow-up:
  - `DEBUG=false alembic heads`: `d0e1f2a3b4c5 (head)`;
  - `DEBUG=false pytest -q tests/integration/test_tenant_auth_context.py`: `16 passed, 1 warning in 8.20s`;
  - `DEBUG=false pytest -q tests/integration/test_workspace_onboarding.py`: `6 failed, 1 warning in 4.80s`, all failing on invalid derived onboarding query reference `SupportAgentProfile.is_active`.
- Follow-up patch:
  - removed the invalid `SupportAgentProfile.is_active` filter from derived onboarding state;
  - made workspace creation assemble onboarding response before commit and rollback on unexpected response-assembly errors;
  - made workspace onboarding integration tests use unique workspace names/slugs so reruns are not affected by rows committed during the failed run;
  - reran backend compile and Ruff on the touched files locally: both passed.
- Phase 1C acceptance status: implementation patched after first database-backed failure; manual database-backed rerun pending.

## Phase 1A Acceptance Closure + Dashboard Performance
- Date: 2026-08-22.
- Branch: `feature/account-workspace-provisioning`.
- Scope: Phase 1A tenant-authority acceptance, stale invitation test setup correction, focused dashboard/workspace performance audit, and verified ticket-list metadata remediation. Invitation resend/reissue, invitation delivery, Invite Employee UI, Manage Employee UI, workspace-owner onboarding, customer identity cleanup, Conversation Orchestrator, Policy Engine, Automation, production hardening, commits, and pushes were not performed.
- Phase 1A acceptance:
  - `tests/integration/test_staff_invitations.py`: `14 passed`;
  - `tests/integration/test_tenant_auth_context.py`: `16 passed`;
  - full backend after acceptance fixes: `575 passed, 0 failed, 0 skipped, 0 xfailed, 0 xpassed, 2 warnings` in `985.23s`;
  - final full backend after performance remediation: `575 passed, 0 failed, 0 skipped, 0 xfailed, 0 xpassed, 2 warnings` in `999.87s`.
- Fixed regressions surfaced by full backend acceptance:
  - restored `UserRepository.exists_with_role()` for bootstrap admin compatibility;
  - updated simulation runner draft/lifecycle calls to pass tenant actor role and valid lifecycle transitions;
  - aligned stale tests/fixtures with tenant-membership authority for assignment, ticket assignee validation, and workforce analytics.
- Performance audit result:
  - important pages inspected: `/dashboard`, `/dashboard/tickets`, `/dashboard/tickets/[ticketId]/workspace`, `/support/tickets`, `/platform/companies`, plus auth/tenant bootstrap and shared analytics/assignment hooks;
  - verified bottleneck: staff ticket-list metadata loaded every customer-visible message for the current page to derive only latest-message and response-needed fields;
  - remediation: `TicketQueryService._message_metadata_by_ticket()` now uses grouped/windowed SQL returning one metadata row per ticket;
  - before/after local DB measurement with 25 tickets x 80 visible messages: old query transferred `2000` rows in `15.92 ms`; new metadata service returned `25` rows in `8.42 ms`; new full `/tickets` service list measured `90.64 ms`.
- Focused post-remediation backend tests: `18 passed, 1 warning`.
- No database migration, cache, frontend redesign, frontend package edit, commit, or push was performed.
- Remaining performance debt: customer message history/detail pagination remains future rich-messaging work; no arbitrary data-limit hiding was added.

## Support Request Idempotency Fix
- Date: 2026-08-19.
- Issue: Replay of support request returned `workflow_status="not_started"` instead of `"queued"` when the background task had not created an `agent_run` record yet.
- Fix: Modified `_get_existing_response` in `support_request.py` to default `workflow_status` to `"queued"` instead of `"not_started"` when no agent runs exist for the ticket.
- Focused Test Results:
  - `test_support_request_is_idempotent_by_header`: 1 passed.
  - `test_support_requests.py`: 19 passed.
  - `test_workspace.py`: 10 passed.
- Full Backend pytest result: 549 passed, 1 failed (the single failed test `test_full_simulation_run` is unrelated to our change).
- Alembic Head: `a7b8c9d0e1f2 (head)`.
- Ruff check: All checks passed.
- Python compileall: Completed successfully.

## Readiness Classification
`Pre-production application hardening in progress. Tenant application remains separate from the platform control plane.`

## Natural Intake + Agent Workspace + DevOps Network Contract
- Date: 2026-08-19.
- Scope: customer intake memory/extraction, agent workspace interaction
  capability gating, active draft reuse behavior, next-action/AI-assist
  presentation, and DevOps network contract documentation. Firebase, AWS
  provisioning, global navigation redesign, tenant authorization weakening,
  commits, and pushes were not performed.
- Customer intake:
  - `/support` now extracts obvious order number, customer email, issue text,
    category, and requested outcome from a natural first customer message;
  - the UI asks only for missing required information before calling the
    authoritative backend `/support/intake/evaluate` verification endpoint;
  - backend verification remains authoritative for order ownership, customer
    identity, category/routing truth, and ticket creation;
  - completed customer portal latency behavior is preserved:
    durable intake commits before immediate portal handoff, while optional
    AI/assignment work runs afterward.
- Agent workspace:
  - workspace responses now include `can_interact_with_customer`;
  - the frontend uses that capability to avoid opening staff SSE, presence,
    typing, and read-receipt endpoints when the viewer has workspace read
    access but lacks customer-interaction authority;
  - assigned agents/supervisors/admins retain authorized realtime behavior;
  - active response draft conflicts are treated as normal active-draft state:
    the workspace refreshes and reuses the existing draft instead of surfacing
    a red 422 error.
- UX:
  - ticket subject remains the workspace title;
  - developer-facing ERP local-workspace wording was removed from the main
    order panel;
  - raw internal enums are humanized through existing presentation helpers;
  - next-action copy now distinguishes waiting-for-customer from agent-response
    required and avoids contradictory instructions;
  - AI assist is organized around next step / known context / suggested or
    optional response, with confidence/risk kept secondary.
- Approval boundaries:
  - support agents are still blocked from approval list/detail review controls;
  - supervisor/administrator approval authority remains backend-enforced.
- Documentation:
  - added `docs/handover/devops-network-contract.md` with verified
    current-state topology, public/private port matrix, health endpoints,
    database/storage/egress requirements, and DevOps decisions still required.
- Validation in this Codex environment:
  - focused frontend intake/workspace tests passed, `2` files / `23` tests;
  - frontend lint and typecheck passed during focused verification;
  - backend Ruff and compileall passed during focused verification;
  - PostgreSQL-backed backend tests remain blocked in this managed environment
    when `127.0.0.1:5432` is unreachable.

## CP1 Platform Control Plane
- Date: 2026-08-19.
- Scope: first internal SupportOps SaaS control plane only. Billing, Stripe,
  tenant provisioning automation, tenant deletion/suspension mutation,
  impersonation, Firebase authorization changes, AWS infrastructure, Groq,
  Ollama, embeddings, and tenant dashboard redesign were not added.
- Architecture:
  - tenant plane remains `/dashboard` and tenant-scoped `/api/v1/*`
    endpoints authorized through `TenantMembership`;
  - platform plane is `/platform` and `/api/v1/platform/*`, authorized through
    explicit global `PlatformAccess`;
  - `platform_admin` is not the same concept as
    `TenantMembership.role=administrator`;
  - platform authorization is stored in SupportOps PostgreSQL state and is not
    derived from Firebase claims, email domains, tenant roles, or environment
    variables.
- Backend implemented:
  - added `PlatformAccess` model with explicit `platform_admin` role and
    `is_active`;
  - added Alembic revision `a7b8c9d0e1f2`, revising `f6a7b8c9d0e1`;
  - added `require_platform_admin` dependency that authenticates a SupportOps
    `User`, then checks active `PlatformAccess`;
  - added read-only endpoints:
    - `GET /api/v1/platform/access`;
    - `GET /api/v1/platform/overview`;
    - `GET /api/v1/platform/tenants`;
    - `GET /api/v1/platform/tenants/{tenant_id}`;
  - platform responses expose tenant/company metadata and aggregates only, not
    message bodies, raw conversation content, attachment metadata, tokens,
    credentials, or customer secrets.
- Bootstrap:
  - `backend/scripts/grant_platform_admin.py` grants `platform_admin` to an
    existing user only;
  - command input is explicit via `SUPPORTOPS_PLATFORM_ADMIN_EMAIL` and
    optional `SUPPORTOPS_PLATFORM_ADMIN_REASON`;
  - the script never creates users, infers access from email, uses Firebase
    claims, or exposes a public HTTP grant endpoint.
- Frontend implemented:
  - added `/platform`, `/platform/companies`, and
    `/platform/companies/[tenantId]`;
  - added a dedicated platform layout/navigation titled
    `SupportOps Platform Console`;
  - `/platform` verifies backend platform access through `/platform/access`;
  - unauthenticated users are redirected to `/login`;
  - authenticated users without active platform access are redirected to
    `/forbidden`;
  - tenant dashboard routes remain conceptually unchanged.
- Validation in this Codex environment:
  - focused frontend CP1/API/navigation tests passed, `3` files / `19` tests;
  - full frontend Vitest passed, `24` files / `132` tests;
  - frontend lint passed;
  - frontend typecheck passed;
  - frontend production build passed, `24/24` static pages;
  - backend `DEBUG=false ruff check .` passed;
  - backend `DEBUG=false python -m compileall app tests -q` passed;
  - `DEBUG=false alembic heads` reports single repository head
    `a7b8c9d0e1f2`.
- Verification blocked in this Codex environment:
  - `pg_isready -h 127.0.0.1 -p 5432` reports no response;
  - `DEBUG=false pytest -q tests/integration/test_platform_control_plane.py`
    exits before collection because PostgreSQL is unreachable;
  - `DEBUG=false pytest -q tests` and `DEBUG=false alembic current` require
    local PostgreSQL availability.

## P1.5 GroqCloud Provider Shift
- Date: 2026-08-19.
- Scope: backend LLM provider selection only. Ollama was preserved for
  explicit local/development use. Embeddings, tenant authorization, Firebase
  auth, frontend behavior, storage abstraction, container image slimming,
  Kubernetes, Terraform, and AWS/network provisioning were not changed in this
  phase.
- Implemented:
  - added `GroqLLMProvider` using GroqCloud's OpenAI-compatible
    `/chat/completions` API through existing `httpx`;
  - added backend-private configuration for `GROQ_API_KEY`, `GROQ_BASE_URL`,
    `GROQ_CHAT_MODEL`, and `GROQ_TIMEOUT_SECONDS`;
  - updated provider selection so `LLM_PROVIDER=groq` selects Groq and
    `LLM_PROVIDER=ollama` preserves the existing Ollama provider;
  - ensured `LLM_PROVIDER=groq` never probes or calls Ollama and never falls
    back to Ollama;
  - preserved `SupportDraftingService` deterministic fallback for disabled LLM,
    provider failures, malformed/empty provider responses, and draft
    validation failures;
  - kept prompt construction, grounding rules, context limits, validation,
    draft telemetry, tenant behavior, authorization, ticket lifecycle,
    approvals, routing, knowledge retrieval, and API contracts unchanged.
- Secret handling:
  - verified `backend/.env` is ignored by git;
  - real Groq values remain only in the local ignored environment file;
  - docs and `.env.example` contain placeholders only.
- Documentation:
  - updated backend env example, environment-variable inventory,
    DevOps handoff, deployment notes, LLM provider docs, AI API docs, and
    system overview to describe GroqCloud as the production LLM path and
    Ollama as optional local/development only.
- Validation in this Codex environment:
  - `DEBUG=false pytest -q tests/test_llm_providers.py
    tests/test_support_drafting.py` passed, `35` tests;
  - full backend DB-backed verification and live Groq smoke are pending in an
    environment with PostgreSQL/network access and the local ignored
    `backend/.env` values.

## P1 Production Storage + Container Readiness
- Date: 2026-08-19.
- Scope: production deployment code readiness only. Tenant authorization,
  Firebase auth, API contracts unrelated to storage, Kubernetes, Terraform,
  cloud networking, commits, and pushes were not performed.
- Storage abstraction:
  - replaced the `/tmp/supportops_storage`-only implementation with a
    `StorageProvider` abstraction;
  - local filesystem storage remains the default for development/tests through
    `STORAGE_PROVIDER=local` and `LOCAL_STORAGE_DIR`;
  - added an S3-compatible private object-storage provider selected with
    `STORAGE_PROVIDER=object` or `STORAGE_PROVIDER=s3`;
  - uploads continue to return opaque storage keys and preserve
    `tenants/{tenant_id}/...` prefixes;
  - downloads still validate attachment metadata, ticket tenant ownership, and
    customer/staff access before opening the stored object;
  - signed URL support exists only behind the provider API and must be called
    after authorization has already validated resource ownership.
- Containerization:
  - added `backend/Dockerfile` and `backend/.dockerignore`;
  - added `frontend/Dockerfile` and `frontend/.dockerignore`;
  - backend container exposes port `8000`, runs production Uvicorn without
    reload, and includes Alembic files for an explicit migration job;
  - frontend container exposes port `3000`, builds with
    `NEXT_PUBLIC_API_BASE_URL`, and runs `next start`;
  - neither image copies `.env` files or runs migrations automatically at app
    startup;
  - `docker-compose.yml` remains PostgreSQL/Redis only.
- Default backend image slimming:
  - moved `sentence-transformers` out of `backend/requirements.txt` and into
    optional `backend/requirements-ml.txt`;
  - default production backend requirements now keep deterministic embeddings
    without installing sentence-transformers, torch, CUDA, cuDNN, or NVIDIA
    runtime packages;
  - optional local semantic embeddings remain available when
    `backend/requirements-ml.txt` is explicitly installed and
    `EMBEDDING_PROVIDER=local` or `EMBEDDING_PROVIDER=sentence-transformers`
    is selected;
  - selecting the local sentence-transformer provider without optional ML
    dependencies now fails clearly without changing the default deterministic
    embedding behavior.
- Documentation:
  - `docs/operations/deployment.md` records the backend/frontend container
    contract, health endpoints, explicit migration command, storage
    expectations, and remaining infrastructure gaps;
  - `docs/operations/environment-variables.md` and `backend/.env.example`
    list storage configuration variable names without secret values.
- Validation in this Codex environment:
  - `DEBUG=false pytest -q tests/test_storage_service.py` passed, `5` tests;
  - `DEBUG=false ruff check .` passed from `backend/`;
  - `DEBUG=false python -m compileall app tests -q` passed from `backend/`;
  - frontend lint passed;
  - frontend typecheck passed;
  - frontend Vitest passed, `23` files / `126` tests;
  - frontend production build passed, `22` static pages;
  - `DEBUG=false alembic heads` reports single head `f6a7b8c9d0e1`.
- Verification blocked in this Codex environment:
  - `DEBUG=false pytest -q tests` exits before collection because PostgreSQL is
    unreachable from the managed environment;
  - `alembic current` cannot complete without PostgreSQL connectivity;
  - local Docker/Podman image builds are blocked by the host Podman Snap
    database static-dir mismatch, not by an application configuration change.
- Infrastructure status:
  - production infrastructure is not provisioned yet;
  - production network design, database/cache/object-store resources, secret
    manager integration, observability, backups, and CI/CD remain external
    DevOps work.

## F1 Firebase Backend Identity Integration
- Date: 2026-08-18.
- Scope: backend Firebase identity verification and SupportOps user linking
  only. Frontend Firebase login, Firebase tenant/role claims, workspace
  redesign, Groq, AWS, and unrelated product features were not started.
- Architecture:
  - Firebase authenticates identity only;
  - SupportOps PostgreSQL remains authoritative for `User`,
    `TenantMembership`, active tenant, tenant-local role, and permissions;
  - legacy SupportOps username/password login and JWT sessions remain
    supported during migration;
  - `/auth/me`, `/auth/tenant-memberships`, and `/auth/tenant-context` keep the
    same API contract after identity resolves to a SupportOps user.
- Implemented:
  - added nullable unique `users.firebase_uid`;
  - added Firebase Admin token verifier adapter with lazy SDK initialization;
  - added safe account-linking by Firebase UID first, then verified email only
    when exactly one existing SupportOps user has no `firebase_uid`;
  - unverified email, missing account, already-linked account, inactive user,
    and unique-link races fail closed;
  - Firebase custom claims are not used for SupportOps tenant, role, or
    permissions;
  - existing `get_current_user` dependency now supports legacy JWT or Firebase
    ID token while returning the same SupportOps `User` object;
  - non-secret Firebase Admin config placeholders were added to
    `backend/.env.example`.
- Migration:
  - added Alembic revision `f6a7b8c9d0e1`, revising `e4f6a7b8c9d0`;
  - migration adds `users.firebase_uid` as nullable with a unique index;
  - migration is non-destructive and preserves existing users.
- Tests added:
  - focused mocked Firebase auth tests cover linked-user authentication,
    invalid/expired/revoked token denial, safe verified-email first-time
    linking, unverified-email denial, database UID uniqueness, Firebase claims
    not supplying tenant role, tenant membership requirement, cross-tenant
    selection denial, legacy login continuity, and `/auth/me` compatibility.
- Validation:
  - `DEBUG=false ruff check .` passed in Codex environment;
  - `DEBUG=false python -m compileall app tests -q` passed in Codex
    environment;
  - `DEBUG=false alembic heads` reports single head `f6a7b8c9d0e1`;
  - DB-backed focused/full test counts are pending user-terminal verification
    after `DEBUG=false alembic upgrade head` because Codex cannot access the
    local PostgreSQL/Podman environment.
- Remaining F1 verification before commit:
  - install/update backend dependencies from `backend/requirements.txt` if
    needed;
  - run `DEBUG=false alembic upgrade head`;
  - run focused Firebase auth tests, tenant-auth tests, T8 tests, full backend,
    Ruff, compileall, and Alembic current/head from the user terminal.

## Pre-Firebase Tenant Context + Role Contract Integration
- Date: 2026-08-18.
- Scope: frontend tenant-auth context integration only. Firebase, Groq, AWS,
  billing, CRM, marketing, ERP, and new product features were not started.
- Implemented:
  - staff authentication now bootstraps `/auth/me` and then the backend
    `/auth/tenant-context` contract;
  - frontend auth context exposes authenticated user, active tenant,
    tenant membership, tenant-local role, and permissions;
  - staff API requests attach the backend-supported `X-Tenant-ID` header after
    tenant context resolves;
  - customer portal API calls remain customer-token scoped and do not inherit
    the staff tenant header;
  - dashboard navigation, redirects, and role-specific presentation now prefer
    `TenantMembership.role` from tenant context over legacy `User.role`;
  - tenant-scoped React Query data is cleared when the resolved tenant context
    changes, preventing stale cross-tenant cache reuse;
  - login uses tenant-local role for the post-login landing route when
    `/auth/tenant-context` is available, with legacy role fallback for local
    development compatibility.
- Validation target:
  - frontend lint, typecheck, Vitest, and production build must remain green
    before Firebase starts.
- Remaining blocker before Firebase:
  - decide whether the first Firebase integration will continue to use the
    legacy default tenant only or introduce an explicit active-tenant selection
    handoff after identity verification.

## Active Tenant Handoff Contract - Pre-Firebase
- Date: 2026-08-18.
- Scope: production-safe active tenant handoff contract before Firebase.
  Firebase, Groq, AWS, billing, CRM, marketing, ERP, workspace redesign, and
  unrelated product features were not started.
- Existing capability audited:
  - `/auth/tenant-context` already validates `X-Tenant-ID` and
    `X-Tenant-Slug` through backend `TenantMembership`;
  - client-selected tenant IDs are not trusted by themselves: membership must
    exist, membership must be active, tenant must be active, and role comes
    from `TenantMembership.role`;
  - inactive membership, inactive tenant, non-member tenant selection, and
    conflicting tenant selector headers are denied by backend auth context.
- Gap found:
  - frontend/Firebase handoff had no discovery contract to distinguish zero,
    one, or multiple active workspaces before tenant-scoped operations.
- Implemented:
  - added `GET /auth/tenant-memberships`, returning active memberships in
    active tenants plus `membership_count`, `default_tenant_id`,
    `requires_selection`, and `no_workspace`;
  - changed no-header tenant-context resolution so exactly one active
    membership auto-resolves, zero active memberships returns a clear
    no-workspace authorization denial, and two or more active memberships
    return `409` requiring explicit `X-Tenant-ID` or `X-Tenant-Slug`;
  - legacy local/dev behavior still works for users with exactly one active
    legacy membership;
  - frontend auth handoff now calls `/auth/tenant-memberships`, auto-selects
    exactly-one membership, shows a no-workspace state for zero memberships,
    and requires explicit tenant selection for multiple memberships before
    rendering tenant-scoped operations;
  - selected tenant changes clear protected React Query cache before fetching
    tenant-scoped data.
- Tests added/updated:
  - backend integration coverage in
    `tests/integration/test_tenant_auth_context.py` for zero memberships, one
    membership, multiple memberships, explicit selection, inactive membership/
    inactive tenant exclusion from handoff, non-member selection denial,
    membership-role changes, and header validation;
  - frontend coverage in `auth-provider.test.tsx`, `api-client.test.ts`, and
    `role-navigation.test.tsx` for handoff bootstrap, no-workspace state,
    multiple-membership selection, tenant header propagation, customer-header
    separation, tenant role authority, and cache clearing.
- Validation in this Codex environment:
  - backend static: `DEBUG=false ruff check .` passed;
  - backend static: `DEBUG=false python -m compileall app tests -q` passed;
  - frontend focused: `auth-provider.test.tsx api-client.test.ts
    role-navigation.test.tsx` passed, `3` files / `19` tests;
  - frontend lint passed;
  - frontend typecheck passed;
  - frontend Vitest passed, `23` files / `126` tests;
  - frontend production build passed, `22` static pages;
  - user-terminal DB-backed tenant-auth integration passed, `14` tests;
  - expected Alembic head remains `e4f6a7b8c9d0`.
- Remaining blocker before Firebase:
  - record the exact full backend suite count after authoritative user-terminal
    verification; do not infer it from Codex sandbox behavior.

## P1 Frontend Loading Regression - Pre-Firebase
- Date: 2026-08-18.
- Scope: frontend tenant-bootstrap/loading stabilization only. Firebase,
  product features, redesign expansion, Docker/Podman configuration changes,
  and backend authorization weakening were not started.
- Resolved:
  - staff bootstrap follows `/auth/me` -> `/auth/tenant-memberships` ->
    active tenant resolution -> `/auth/tenant-context`;
  - auth, tenant-membership, and tenant-context queries do not retry
    authorization failures into loops;
  - initial tenant resolution does not clear protected React Query cache merely
    because the first tenant context became available;
  - protected cache clearing remains reserved for session changes, explicit
    tenant switches, and resolved identity/tenant changes;
  - tenant-scoped staff requests wait for active tenant context before normal
    dashboard rendering;
  - customer/support routes remain independent of staff `X-Tenant-ID`.
- Current authoritative frontend verification:
  - lint passed;
  - typecheck passed;
  - Vitest passed, `23` files / `126` tests;
  - production build passed;
  - `22` of `22` static pages generated.
- Backend verification:
  - tenant-auth integration passed from user terminal, `14` tests;
  - full backend suite count is pending authoritative user-terminal reporting;
  - expected Alembic head is `e4f6a7b8c9d0`.
- Firebase status:
  - Firebase has not been started.

## Tenancy Phase T8 - Final Two-Tenant Security Regression
- Date: 2026-08-13.
- Branch inspected: `supervisor-product-completion-phase-1-5`.
- Scope: final two-tenant backend security audit/regression only. Firebase,
  frontend, Groq, AWS, and unrelated features were not started.
- Audit classification:
  - customers, orders, tickets, lifecycle/subresources, queues, routing,
    assignments, support-agent profiles/workload, knowledge/vector retrieval,
    approvals, AI processing, agent runs/traces, attachments/storage,
    conversations/messages, realtime, notifications/SLA scans, analytics,
    memory, evaluations, and simulations are tenant-owned or tenant-derived;
  - evaluation datasets/executions/results and simulation runs/reports are
    tenant-owned because they expose or derive tenant-sensitive payloads,
    expected queues/policies, actual routing/policy/safety outputs, ticket/
    customer/agent-run/approval/message IDs, and operational errors.
- Implemented during T8:
  - added final focused suite
    `tests/integration/test_tenant_end_to_end_security_regression.py`;
  - the suite builds independent Tenant A and Tenant B fixtures with admins,
    supervisors, agents, customers, orders, tickets, conversations, messages,
    attachments, queues, agent profiles, knowledge docs with same slug,
    notifications, agent runs, approvals, analytics state, memory targets,
    evaluation datasets/executions/results, and simulation runs;
  - tests assert cross-tenant direct UUID denial, list/search exclusion,
    relationship spoofing denial, mutation denial, realtime presence denial,
    storage download non-disclosure, notification exclusion, analytics
    pre-aggregation filtering, evaluation/simulation ownership, and same-slug
    knowledge isolation.
- Vulnerabilities found/fixed:
  - no new production vulnerability was reproduced during this T8 pass;
  - the previously unresolved evaluation/simulation ownership question had
    already been resolved with schema-backed tenant ownership in Alembic head
    `e4f6a7b8c9d0`.
- Migration:
  - no new migration added in T8.
  - Current Alembic head remains `e4f6a7b8c9d0`, which added tenant ownership
    for evaluation datasets, evaluation executions, and simulation runs.
- Validation in this Codex environment:
  - `DEBUG=false ruff check .`: passed;
  - `DEBUG=false python -m compileall app tests -q`: passed;
  - `DEBUG=false alembic heads`: single head `e4f6a7b8c9d0`;
  - `DEBUG=false pytest -q tests/integration/test_tenant_end_to_end_security_regression.py`:
    blocked before collection because PostgreSQL is unreachable;
  - combined T1-T8 tenant isolation pytest command: blocked before collection
    for the same reason;
  - full backend pytest command: blocked before collection for the same reason;
  - PostgreSQL readiness check: `127.0.0.1:5432 - no response`;
  - `DEBUG=false alembic current`: no current revision could be reported
    because the database is unreachable.
- Readiness:
  - do not claim multi-tenancy complete until the focused T8 suite, all
    T1-T8 tenant isolation tests, full backend tests, and Alembic current/head
    are green against the real PostgreSQL database.

## Tenancy Phase T7 - Remaining Operational Surface Isolation
- Date: 2026-08-13.
- Branch inspected: `supervisor-product-completion-phase-1-5`.
- Scope: tenant isolation only for conversations, messages, staff realtime/
  presence/receipt endpoints, notification inbox/history operations, analytics
  aggregations, agent-run evaluation access, memory endpoints, and remaining
  simulation role guards. T8 final security regression, Firebase, frontend,
  Groq, and AWS were not started.
- Implemented:
  - conversation reads/lists/updates now resolve through
    `Conversation -> Ticket.tenant_id`;
  - conversation creation pre-validates the target ticket in the active tenant;
  - message reads/lists/creates resolve the conversation through the active
    tenant before authorizing sender behavior;
  - staff realtime event, presence, typing, and receipt endpoints validate
    `Ticket.tenant_id` before opening streams or mutating state;
  - notification inbox, unread count, read-all, read/acknowledge/dismiss, and
    ticket-notification history operations are scoped to the active tenant
    through owned ticket or queue;
  - SLA alert scanning accepts the active tenant and filters agent runs through
    `AgentRun -> Ticket.tenant_id`;
  - analytics routes now use tenant-aware supervisor context and all ticket,
    agent-run, approval, notification, queue, agent-profile, safety, lifecycle,
    and memory metrics filter tenant before count/group aggregation;
  - agent-run evaluation reads/writes validate `AgentRun -> Ticket.tenant_id`
    before returning or creating evaluation data;
  - memory routes validate ticket, conversation, or customer ownership inside
    the active tenant before invoking summary/context/memory services;
  - simulation endpoints now require tenant-aware administrator/supervisor
    roles instead of global-only role dependencies.
- Focused tests added:
  - `tests/integration/test_tenant_t7_remaining_isolation.py` with coverage for
    cross-tenant conversation/message denial, realtime presence denial,
    notification inbox isolation, analytics tenant aggregation, agent-run
    evaluation denial, and memory ticket/customer denial.
- Migration:
  - no migration added.
  - Note: true tenant ownership for `simulation_runs` and evaluation
    dataset/execution resources is not represented by the current schema; this
    remains a T8 risk/schema decision rather than a fake tenant filter.
- Validation in this Codex environment:
  - `DEBUG=false ruff check .`: passed;
  - `DEBUG=false python -m compileall app tests -q`: passed;
  - `DEBUG=false alembic heads`: single head `d3e4f6a7b8c9`;
  - `DEBUG=false pytest -q tests/integration/test_tenant_t7_remaining_isolation.py -vv`:
    blocked by test preflight because PostgreSQL is unreachable;
  - PostgreSQL readiness check: `127.0.0.1:5432 - no response`;
  - `DEBUG=false alembic current`: blocked/hangs while waiting for the
    unreachable database and was interrupted.
- Remaining T8 risks:
  - run T7 focused, relevant regression, and full backend suites once
    PostgreSQL is available;
  - decide whether evaluation datasets/executions and simulation runs need real
    `tenant_id` columns or remain platform/global operational resources;
  - perform the final cross-tenant security regression over all T1-T7 surfaces.

## Tenancy Phase T6 - Approval, AI, and Storage Isolation
- Date: 2026-08-13.
- Branch inspected: `supervisor-product-completion-phase-1-5`.
- Baseline commit before T6: `abbe245` (`Complete T5 knowledge vector tenant isolation`).
- Scope: tenant isolation only for approval requests/workflows, AI/agent run
  processing and read APIs, approval review/decision APIs, agent-run list
  APIs, trace reads keyed by agent run/ticket, attachment storage upload and
  download authorization, and attachment storage-key binding where message
  creation persists uploaded files. T7 analytics/evaluation/realtime/
  conversation/memory, Firebase, frontend, Groq, and AWS were not started.
- Implemented:
  - AI processing routes now use tenant-aware supervisor context and validate
    the requested ticket through `Ticket.tenant_id` before creating an agent
    run;
  - agent-run reads, step reads, approval reads, approval review helpers, and
    approve/reject actions resolve through the owning run/approval ticket's
    tenant before returning or mutating data;
  - approval and agent-run list services filter by `Ticket.tenant_id` before
    pagination and final row loading;
  - repository helpers were added for tenant-scoped `AgentRun` and
    `ApprovalRequest` direct UUID lookups;
  - trace endpoints validate the owning ticket/run tenant before exposing trace
    and step details;
  - support-request AI enrichment passes the newly-created ticket tenant into
    the agent workflow;
  - storage uploads now create tenant-safe keys under
    `tenants/{tenant_id}/...`;
  - storage downloads resolve attachment metadata through
    message -> conversation -> ticket and verify `Ticket.tenant_id` before
    checking file existence or returning the file;
  - customer downloads still require owning-customer access and
    customer-visible message visibility;
  - message attachment persistence rejects tenant-prefixed storage keys whose
    tenant prefix does not match the owning ticket tenant, preventing uploaded
    objects from being spoof-attached across tenants;
  - focused two-tenant regression coverage was added for cross-tenant approval
    reads/actions, agent-run list isolation, AI ticket processing isolation,
    cross-ticket/cross-tenant AI context rejection, same-tenant AI reads, same
    tenant storage download, cross-tenant storage denial, and upload-key
    spoofing rejection.
- Migration:
  - no migration added; T6 derives tenant ownership from existing
    `Ticket.tenant_id` through `AgentRun.ticket_id`, `ApprovalRequest` ->
    `AgentRun`, and message attachment -> message -> conversation -> ticket.
- Validation in this Codex environment:
  - `DEBUG=false ruff check .`: passed;
  - `DEBUG=false python -m compileall app tests -q`: passed;
  - `DEBUG=false alembic heads`: single head `d3e4f6a7b8c9`;
  - PostgreSQL-backed T6 focused, relevant regression, full backend, and
    `alembic current` verification are blocked because PostgreSQL is not
    reachable (`127.0.0.1:5432 - no response`) and compose/podman fails before
    startup with:
    `database static dir ".../snap/code/249/.../libpod" does not match ".../snap/code/253/.../libpod"`.
- Remaining TENANCY work:
  - T7 must isolate analytics, evaluation, realtime/conversations/messages as
    first-class resources, memory, simulations, notifications listing, and any
    remaining operational/reporting surfaces;
  - conversation/message route conversion is still deferred except for the
    attachment storage-key ownership guard required by T6.

## Tenancy Phase T5 - Knowledge and Vector Retrieval Isolation
- Date: 2026-08-13.
- Branch inspected: `supervisor-product-completion-phase-1-5`.
- Baseline commit before T5: `26c5dab` (`Complete T4 queue routing assignment tenant isolation`).
- Scope: tenant isolation only for knowledge documents, knowledge chunks,
  embeddings, vector/hybrid retrieval, policy retrieval, knowledge ingestion,
  activation/archive/update, embedding backfill, and agent/RAG knowledge context
  reads. T6 approvals/AI/storage, analytics, Firebase, frontend, Groq, and AWS
  were not started.
- Implemented:
  - knowledge API routes now use T2 tenant-aware staff/admin dependencies;
  - document create assigns `tenant_id` from active tenant server-side;
  - document list/read/update/ingest/activate/archive/search are tenant-scoped;
  - duplicate content checks and slug versioning are tenant-scoped;
  - active-version archival during activation is tenant-scoped;
  - lexical, vector, and hybrid chunk queries filter
    `KnowledgeDocument.tenant_id == tenant_id` before ranking;
  - embedding backfill is tenant-scoped through the owning document;
  - `KnowledgeRetrievalService.retrieve()` requires an authoritative tenant ID;
  - deterministic agent nodes pass `ticket.tenant_id` into knowledge retrieval,
    making ticket tenant the authoritative source for AI/RAG context;
  - focused two-tenant tests were added for document read/list, search, vector
    retrieval, policy lookup, cross-tenant mutation denial, same-slug documents
    across tenants, and same-tenant ranking preservation.
- Migration:
  - added `d3e4f6a7b8c9` (`tenant local knowledge uniqueness`);
  - reason: strict tenant-local knowledge isolation requires same slug/version
    values to coexist across tenants;
  - converts knowledge document uniqueness from `UNIQUE(slug, version)` to
    `UNIQUE(tenant_id, slug, version)`.
- Validation in this Codex environment:
  - `DEBUG=false ruff check .`: passed;
  - `DEBUG=false python -m compileall app tests -q`: passed;
  - `DEBUG=false alembic heads`: single head `d3e4f6a7b8c9`;
  - PostgreSQL-backed T5 focused, relevant regression, full backend, and
    `alembic current` verification are blocked because PostgreSQL is not
    reachable in this environment (`127.0.0.1:5432 - no response`).
- Remaining TENANCY work:
  - T6 must isolate deferred approval/AI/storage surfaces;
  - analytics, storage/download checks, realtime, conversations/messages,
    memory, simulations, and remaining operational surfaces still require
    tenant isolation review in later phases.

## Tenancy Phase T4 - Queue, Routing, and Assignment Isolation
- Date: 2026-08-12.
- Branch inspected: `supervisor-product-completion-phase-1-5`.
- Baseline commit before T4: `0cbc935` (`Complete T3 customer order ticket tenant isolation`).
- Scope: tenant isolation only for support queues, queue entries, routing,
  ticket assignment, support agent profiles required for assignment, and
  workload/capacity queries used by assignment. T5 knowledge/vector isolation,
  approvals, analytics, Firebase, frontend, Groq, and AWS were not started.
- Implemented:
  - assignment routes now use T2 tenant-aware role dependencies and
    `TenantMembership.role` for route authorization;
  - queue list/read/create/update operations are scoped to the active tenant;
  - support agent profile list/read/create/update operations are scoped to the
    active tenant;
  - support agent profile creation requires an active staff/supervisor/admin
    membership in the active tenant;
  - queue membership add/remove operations validate both agent profile and queue
    inside the active tenant;
  - ticket assignment read/history, manual assignment, automatic assignment,
    queueing, assign-next, reassignment, unassignment, and workload endpoints
    validate active tenant ownership;
  - automatic candidate queries filter support agent profiles by
    `SupportAgentProfile.tenant_id == queue.tenant_id` before scoring;
  - assignment target validation rejects cross-tenant ticket/queue/profile
    combinations with normal not-found behavior;
  - same-tenant scheduling, fairness, SLA-risk, and capacity scoring remain
    unchanged after tenant prefiltering.
- Migration:
  - added `c2d3e4f6a7b8` (`tenant local assignment uniqueness`);
  - reason: strict tenant-local queue/profile isolation requires queue names and
    agent profiles to be unique per tenant, not globally;
  - converts `support_queues.name` uniqueness to
    `UNIQUE(tenant_id, name)`;
  - converts `support_agent_profiles.user_id` uniqueness to
    `UNIQUE(tenant_id, user_id)`.
- Validation in this Codex environment:
  - `DEBUG=false ruff check .`: passed;
  - `DEBUG=false python -m compileall app tests -q`: passed;
  - `DEBUG=false alembic heads`: single head `c2d3e4f6a7b8`;
  - PostgreSQL-backed T4 focused, relevant regression, full backend, and
    `alembic current` verification are blocked because PostgreSQL is not
    reachable and compose/podman fails before starting services with:
    `database static dir ".../snap/code/249/.../libpod" does not match ".../snap/code/253/.../libpod"`.
- Remaining TENANCY work:
  - T5 must isolate knowledge/vector retrieval;
  - approvals, analytics, storage/download checks, realtime,
    conversations/messages, memory, simulations, and other deferred surfaces
    remain open for later tenant-isolation phases.

## Tenancy Phase T3 - Customer, Order, and Ticket Isolation
- Date: 2026-08-12.
- Branch inspected: `supervisor-product-completion-phase-1-5`.
- Baseline commit: `8c88c6e` (`Complete T2 tenant-aware auth context`).
- Scope: tenant isolation only for customers, orders, and tickets. T4, Firebase,
  frontend changes, Groq, AWS, queues/routing, knowledge/vector retrieval,
  approvals, analytics, and storage were not started.
- Implemented:
  - customer, order, and ticket repositories now expose tenant-scoped lookup/list
    helpers for direct UUID, external-number, and customer-owned access;
  - create operations assign the active tenant server-side and do not trust
    client-provided `tenant_id`;
  - customer/order/ticket API routes resolve `TenantAuthContext` or tenant role
    guards before reading or mutating resources;
  - customer/order/ticket reads, lists, updates, and ticket lifecycle/status
    changes verify active tenant ownership before using the target resource;
  - ticket list/search/count queries filter by active tenant;
  - order/customer/ticket relationships are validated inside the active tenant,
    so a ticket cannot be created for a cross-tenant customer/order pair;
  - ticket subresource routes that operate by `ticket_id` perform a tenant-scoped
    ticket pre-check before invoking existing note, workspace, draft,
    attachment, or summary services;
  - public legacy order verification is constrained to the deterministic legacy
    tenant for compatibility.
- Security status:
  - Tenant A cannot read or update Tenant B customers, orders, or tickets through
    the scoped routes;
  - cross-tenant UUID lookups return the same not-found/denied behavior used by
    the existing repositories/APIs;
  - membership role from T2 remains the authorization source for tenant-aware
    role guards;
  - full tenant isolation is still not complete for queues/routing, analytics,
    approvals, storage/download checks, knowledge/vector retrieval, realtime,
    conversations/messages, memory, simulations, and other T4+ surfaces.
- Validation in this Codex environment:
  - touched-file `DEBUG=false ruff check ...`: passed;
  - touched-file `DEBUG=false python -m compileall ... -q`: passed;
  - PostgreSQL-backed focused T3 tests are blocked because PostgreSQL is not
    reachable and compose/podman fails before starting services with the host
    Snap storage mismatch:
    `database static dir ".../snap/code/249/.../libpod" does not match ".../snap/code/253/.../libpod"`.
- Remaining TENANCY work:
  - T4 must apply tenant isolation to the deferred surfaces above;
  - Firebase remains blocked until tenant-aware resource enforcement is complete
    across all externally reachable boundaries.

## Tenancy Phase T2 - Tenant-Aware Auth Context
- Date: 2026-08-12.
- Branch inspected: `supervisor-product-completion-phase-1-5`.
- Baseline commit: `8f082e1` (`Complete T1 multi-tenant foundation`).
- Scope: tenant-aware authentication/authorization context only. T3 tenant resource filtering, Firebase, frontend changes, Groq, AWS, and broad ticket/order/queue/knowledge scoping were not started.
- Implemented:
  - added `AuthContext` with authenticated global `User`, active `Tenant`, validated `TenantMembership`, and membership `role`;
  - added reusable `get_current_auth_context` dependency;
  - added tenant-aware role guards based on `TenantMembership.role`;
  - active tenant can be selected by `X-Tenant-ID` or `X-Tenant-Slug`, and membership is always validated before context is returned;
  - no tenant selector defaults only to the deterministic legacy tenant membership for compatibility;
  - inactive memberships and inactive tenants are denied;
  - existing `/auth/login`, `/auth/me`, and legacy `/auth/permissions` behavior remains unchanged;
  - added `/auth/tenant-context` to expose the resolved tenant context for T2 verification and future client integration;
  - new users created through `UserService` receive a legacy tenant membership so current user creation/login flows can resolve the compatibility default context after T1.
- Security status:
  - membership role is authoritative for tenant-aware guards;
  - global `User.role` is still available for legacy endpoints but is not used by T2 tenant-aware guards;
  - a tenant administrator membership is tenant-local and does not grant administrator context in another tenant;
  - full resource isolation is still not implemented until T3 scopes repositories/routes.
- Validation in this Codex environment:
  - touched-file Ruff/compileall: passed.
  - `DEBUG=false ruff check .`: pending below in this run.
  - DB-backed focused T2 tests are blocked in this environment because PostgreSQL is unreachable and compose/podman reports the host Snap storage mismatch.
- Remaining TENANCY work:
  - T3 must apply tenant context to domain resource queries and mutations for tickets, customers, orders, queues, assignments, approvals, knowledge/vector retrieval, analytics, storage, notifications, and related APIs.
  - Firebase remains blocked until tenant-aware resource enforcement is ready.

## Tenancy Phase T1 - Tenant Foundation and Safe Legacy Backfill
- Date: 2026-08-12.
- Branch inspected: `supervisor-product-completion-phase-1-5`.
- Commit inspected before changes: `9ce1613` (`Freeze pre-Firebase release baseline`).
- Scope: data-model foundation only. Firebase, Groq, AWS, tenant switching UI, tenant-scoped knowledge retrieval, tenant-scoped assignment/routing, and tenant-scoped approvals were not started.
- Initial worktree state: clean.
- Implemented foundation:
  - added first-class `Tenant` with `name`, immutable-routing-ready unique `slug`, `status`, timestamps, and UUID primary key;
  - added `TenantMembership` with `(tenant_id, user_id)` uniqueness, tenant-local role, active flag, timestamps, and UUID primary key;
  - preserved `User` as the global login identity and preserved legacy `User.role` for current authorization compatibility;
  - added deterministic legacy tenant identity:
    - name: `SupportOps Legacy Workspace`;
    - slug: `supportops-legacy`;
    - id: `00000000-0000-0000-0000-000000000001`;
  - added direct non-null `tenant_id` ownership to T1 root entities:
    - `customers`;
    - `orders`;
    - `tickets`;
    - `support_queues`;
    - `support_agent_profiles`;
    - `knowledge_documents`;
  - added minimal tenant and tenant-membership repository/service helpers for lookup/creation.
- Backfill strategy:
  - migration creates the legacy tenant deterministically;
  - migration creates one legacy tenant membership for each existing `users` row, mapping `users.role` to `tenant_memberships.role` and `users.is_active` to `tenant_memberships.is_active`;
  - root-entity `tenant_id` columns are non-null and default to the legacy tenant for current T1 compatibility;
  - current authentication and authorization still use legacy global `User.role`.
- Deliberately deferred entities:
  - conversations, messages, attachments, lifecycle events, response drafts, internal notes;
  - approval requests, agent runs, notifications, evaluation datasets/executions, simulation objects;
  - ticket assignments and queue entries duplicate tenant fields.
- Important security status:
  - `T1 provides data-model foundation only; tenant authorization is not yet enforced.`
  - Cross-tenant API isolation is still not complete.
  - Firebase remains blocked until T2/T3 tenant-aware authorization work is implemented.
- Alembic:
  - new revision: `b1c2d3e4f6a7` (`add tenant foundation`);
  - current head after file creation: single head `b1c2d3e4f6a7`;
  - offline SQL generation for `de45f6a7b8c9:b1c2d3e4f6a7` and downgrade back to `de45f6a7b8c9` succeeded.
- Validation in this Codex environment:
  - `DEBUG=false python -m compileall app tests -q`: passed.
  - `DEBUG=false ruff check .`: passed.
  - `DEBUG=false alembic heads`: single head `b1c2d3e4f6a7`.
- Blocked validation:
  - PostgreSQL-backed focused tests, full backend `pytest -q tests`, `alembic current`, and online `alembic upgrade head` are blocked because local PostgreSQL is down and Podman cannot start compose services due a host Snap/Podman storage mismatch:
    `database static dir ".../snap/code/249/.../libpod" does not match ".../snap/code/253/.../libpod"`.
  - No database wipe was attempted.
- T1 verification recovery note:
  - The reported `245 passed, 213 failed` run is consistent with database schema drift: the ORM selected `customers.tenant_id`, but the physical integration database had not been upgraded to Alembic head `b1c2d3e4f6a7`.
  - `tests/conftest.py` now performs a T1 schema preflight for full/integration pytest runs so a behind/unreachable database fails once with an actionable migration message instead of hundreds of cascading `UndefinedColumnError` failures.
  - Unit-only pytest targets that do not require PostgreSQL are not forced through this preflight.
- Remaining TENANCY work:
  - T2 must introduce tenant-aware auth context and membership-based authorization;
  - T3 must tenant-scope repositories/routes for tickets, customers, orders, staff operations, queues/routing, approvals, knowledge/vector retrieval, analytics, notifications, and storage;
  - global `User.role` must remain legacy-only until replaced by tenant membership roles.

## Post-Phase-5 Defect Remediation Pass
- Date: 2026-08-11.
- Branch inspected: `supervisor-product-completion-phase-1-5`.
- Commit inspected: `f424c90`.
- Scope: focused P1/P2 defect remediation only. Phase 6 was not started, and no LangGraph/LangChain/CrewAI/AutoGen/new-agent architecture was introduced.
- Confirmed defects fixed:
  - customer owners could use generic operational ticket/attachment endpoints and receive staff-only attachment metadata or routing/lifecycle fields;
  - customers could use generic `POST /tickets` to supply internal priority, routing/source, and order fields;
  - malformed-email handoff could claim saved state while `/support/requests` rejected the invalid email;
  - duplicate same-payload resolve could hit an unbound local ticket refresh path;
  - active assignments and waiting queue entries were not enforced as mutually exclusive;
  - terminal queued tickets could remain schedulable;
  - support intake UI fabricated agent identity, assignment, queue bypass, and wait-time claims;
  - SLA workload warning calculations did not use persisted `created_at`;
  - fairness used active assignment rows only instead of recent assignment history;
  - queue workload returned no real waiting count;
  - customer-safe resolved wording conflicted with the confirmation prompt;
  - feedback creation could race on the `(ticket_id, customer_id)` unique constraint;
  - ticket summary source version used `Ticket.updated_at`, allowing summary writes to invalidate themselves.
- Partially confirmed and fixed defensively:
  - feedback sequential idempotency existed, but concurrent insert could still raise an expected uniqueness `IntegrityError`.
- Important behavior after fix:
  - generic `/tickets/...` read/create/attachment routes are staff operational APIs;
  - customer reads remain under `/customer/tickets/...` and expose only customer-safe status, summary, attachment, and workflow fields;
  - invalid/unverified contact handoff persists using an unverified synthetic account email plus customer metadata preserving the raw contact as unverified evidence;
  - duplicate same-payload resolve is idempotent and does not duplicate lifecycle events or confirmation prompts;
  - enqueue rejects already-assigned tickets, assignment closes waiting entries, and resolved/closed waiting tickets are cancelled/skipped by `assign-next`;
  - customer-facing support intake text now says the request was saved and directs the user to the portal without inventing Mina, wait time, or assignment state;
  - SLA workload uses persisted `created_at`/`sla_due_at`;
  - fairness uses a simple 24-hour recent-assignment count plus last-assigned timestamp before stable tie-breakers;
  - queue workload returns SQL-aggregated waiting counts;
  - `RESOLVED + feedback_state=eligible` maps to customer status `resolution_proposed` / `Resolution proposed`;
  - feedback insert handles the expected uniqueness race by returning the authoritative existing feedback row after rollback;
  - ticket-summary source versions now use meaningful source inputs rather than generic `updated_at`.
- Duplicate summary-refresh audit:
  - assignment no longer routes the authoritative “agent joined” message through `MessageService`, avoiding a separate message summary refresh before the assignment refresh;
  - customer message creation skips its own forced summary refresh when the message already caused a lifecycle transition and lifecycle refresh;
  - lifecycle summary refresh remains non-blocking so summary failure does not roll back successful ticket mutation.
- No migration was added; existing schema supported the remediation.
- Validation completed in this Codex sandbox:
  - `DEBUG=false ruff check .`: passed.
  - `DEBUG=false python -m compileall app tests -q`: passed.
  - Non-DB backend focused command covering assignment/lifecycle/status/summary/support-context units: 65 passed.
  - Backend collection: 452 tests collected.
  - `DEBUG=false alembic heads`: single head `de45f6a7b8c9`.
  - Frontend focused: `npm run test -- support-page.test.tsx customer-portal-pages.test.tsx --run`: 2 files passed, 7 tests passed.
  - Frontend full suite from this pass: `npm run lint` passed with 0 errors and 18 warnings; `npm run typecheck` passed; `npm run test -- --run` passed 23 files and 108 tests; `npm run build` passed with 22 static routes.
- Blocked in this Codex sandbox:
  - `DEBUG=false alembic current` hung and was interrupted after 30 seconds;
  - DB-backed pytest similarly hangs at PostgreSQL-backed setup in this sandbox.
  - Real PostgreSQL-backed focused suites, full backend `pytest -q tests`, Alembic current/upgrade/current, and live workflow verification must be run locally before the branch can be called merge-ready.
- Local PostgreSQL follow-up from the user's run:
  - Alembic verified locally at single head/current `de45f6a7b8c9`.
  - The focused DB integration group initially had 2 failures out of 83:
    - malformed-email handoff used synthetic `@supportops.invalid`, which
      `EmailStr` rejects as a reserved/special-use domain;
    - the terminal queued-ticket regression was not deterministic against
      pre-existing waiting rows in the shared canonical queue, and `resolve()`
      also contained an unsafe pre-commit ORM refresh that could erase pending
      resolution state.
  - Follow-up fixes:
    - synthetic unverified account emails now use a syntactically valid
      `supportops-unverified.com` address while preserving the raw malformed
      contact as unverified metadata;
    - `TicketLifecycleService.resolve()` no longer refreshes the ticket before
      commit;
    - the terminal queue integration test cancels pre-existing waiting rows for
      its queue before creating its deterministic stale/valid scenario.
  - Verified locally through unsandboxed PostgreSQL-backed pytest:
    - exact failing tests: 2 passed in 20.16s;
    - full focused integration group from the user log:
      `tests/integration/test_support_authorization.py`,
      `tests/integration/test_tickets.py`,
      `tests/integration/test_messages.py`,
      `tests/integration/test_support_requests.py`,
      `tests/integration/test_assignments.py`,
      `tests/integration/test_ticket_summaries.py`,
      `tests/integration/test_resolution_feedback.py`: 83 passed in 144.39s.
  - Post-fix static gates:
    - `DEBUG=false ruff check .`: passed.
    - `DEBUG=false python -m compileall app tests -q`: passed.

## Supervisor Product Gap Gate A and Phase 2
- Gate A PostgreSQL verification is now complete against local PostgreSQL 17.10.
- Alembic:
  - `DEBUG=false alembic current`: `bb23d4e5f6a7 (head)`.
  - `DEBUG=false alembic heads`: single head `bb23d4e5f6a7`.
  - `DEBUG=false alembic upgrade head`: applied `aa12c3d4e5f6 -> bb23d4e5f6a7`.
- Gate A fixes made during verification:
  - added DB-level ticket evidence idempotency via `UNIQUE (ticket_id, source_message_attachment_id)`;
  - ticket evidence replay now uses `ON CONFLICT DO NOTHING`;
  - fixed reopen lifecycle state so reopened tickets clear stale `resolved_at`, `resolution_code`, `resolution_summary`, and `closure_reason`;
  - updated stale authorization/lifecycle tests to assert the hardened status-patch contract and transition envelope.
- Phase 2 implemented:
  - `SupportRequestCreate.order_number` is optional;
  - ticket creation can proceed with nullable `Ticket.order_id` while purchase verification is pending;
  - added backend-owned `POST /support/intake/evaluate` for structured intake state;
  - structured state tracks known, missing, verified, and unverified fields, email syntax status, customer lookup status, order verification status, alternative order evidence, attempt count, and next required action;
  - alternative order recovery deterministically searches customer orders by verified email plus product/model/date evidence;
  - privacy-safe customer messages avoid account-enumeration details while retaining internal reasons;
  - repeated malformed/failed verification transitions to human handoff instead of looping;
  - frontend `/support` now consumes backend intake decisions and no longer calls the public order verification route as the authoritative workflow.
- Phase 2 verification:
  - Part A live PostgreSQL idempotency check: Alembic at `bb23d4e5f6a7 (head)`, `duplicate_ticket_attachment_sources=0`, and `UNIQUE (ticket_id, source_message_attachment_id)` present on `ticket_attachments`.
  - Expanded Phase 2 DB-backed matrix: `DEBUG=false pytest -q tests/integration/test_support_requests.py`: 17 passed.
  - Attachment/provenance/customer-visibility focused checks: `DEBUG=false pytest -q tests/integration/test_messages.py::test_message_attachment_creates_idempotent_ticket_evidence tests/integration/test_storage.py tests/integration/test_customer_portal.py tests/integration/test_tickets.py`: 11 passed.
  - Gate A full backend suite before Phase 2: `DEBUG=false pytest -q tests`: 400 passed in 541.28s.
  - Final backend static/full suite after expanded Phase 2 matrix: `DEBUG=false ruff check .`, `DEBUG=false python -m compileall app tests -q`, and `DEBUG=false pytest -q tests`: 412 passed in 411.76s.
  - Final frontend: `npm run lint` passed with 0 errors and 18 warnings; `npm run typecheck` passed; `npm run test -- --run` passed 23 files and 105 tests; `npm run build` passed with 22 static routes.

## Supervisor Product Gap Phase 3
- Scope: role-wise routing, waiting queue semantics, queue scheduling, weighted workload assignment, fair automatic candidate selection, and auditable no-capacity/no-agent outcomes.
- Added `ticket_queue_entries` for waiting queue ownership while preserving `ticket_assignments` as active agent ownership/history.
- Added one-waiting-entry-per-ticket partial uniqueness and queue-order indexes.
- Added `queue_enqueued` and `queue_assignment_failed` assignment events.
- Added supervisor endpoints:
  - `POST /assignments/tickets/{ticket_id}/enqueue`;
  - `POST /assignments/queues/{queue_id}/assign-next`.
- Queue scheduling order is priority, SLA risk, queue entry timestamp, then ticket ID.
- Automatic candidate selection now gates by role, active membership, availability, active shift, and hard capacity before scoring.
- Workload scoring is weighted by ticket lifecycle status, priority, and SLA risk instead of raw active assignment count only.
- Fairness now considers recent/last assignment before stable UUID tie-break.
- No eligible/no capacity outcomes leave the ticket in the selected waiting queue and emit auditable metadata instead of silently discarding the routing decision.
- Assignment metadata now includes queue, required role, candidate count, exclusion summary, selected agent, workload/capacity details, scheduling reason, and assignment method.

## Supervisor Product Gap Phase 3 Verification
- Static:
  - Command: `DEBUG=false ruff check app/services/assignment.py app/api/v1/assignments.py app/schemas/assignment.py app/models/ticket_queue_entry.py app/models/ticket_assignment_event.py alembic/versions/cd34e5f6a7b8_add_ticket_queue_entries.py`
  - Result: passed.
  - Command: `DEBUG=false ruff check .`
  - Result: passed.
- Compile:
  - Command: `DEBUG=false python -m compileall app/services/assignment.py app/api/v1/assignments.py app/schemas/assignment.py app/models/ticket_queue_entry.py app/models/ticket_assignment_event.py -q`
  - Result: passed.
- Unit:
  - Command: `DEBUG=false pytest -q tests/test_assignment_service.py`
  - Result: 32 passed.
- Alembic:
  - Command: `DEBUG=false alembic heads`
  - Result: single head `cd34e5f6a7b8`.
- Blocked inside Codex sandbox:
  - `DEBUG=false pytest -q tests/test_assignment_service.py tests/integration/test_assignments.py` started and then hung during DB-backed integration after the unit dots.
  - `DEBUG=false alembic current` also hung after static/compile work.
  - This matches the previously diagnosed sandbox-localhost PostgreSQL limitation. Apply the migration and run focused/full DB suites locally with the backend `.venv`.
- Local PostgreSQL follow-up from 2026-08-11 showed two Phase 3 focused integration failures:
  - the no-capacity test reused canonical queue state and could auto-assign to another existing member;
  - assign-next response serialization accessed an expired queue-entry ORM object after commit.
- Follow-up fixes:
  - the no-capacity test now disables pre-existing active members for the target queue before creating the capacity-1 profile;
  - the urgent-first assign-next test now also disables pre-existing active members for the target queue before creating its deterministic profile;
  - assign-next reloads the queue entry and assignment after the final commit before response serialization.
- Post-fix sandbox validation:
  - `DEBUG=false ruff check app/services/assignment.py tests/integration/test_assignments.py`: passed.
  - `DEBUG=false python -m compileall app/services/assignment.py tests/integration/test_assignments.py -q`: passed.
  - `DEBUG=false pytest -q tests/test_assignment_service.py`: 32 passed.
  - Focused DB rerun for the two failed integration tests still hung inside the sandbox; rerun locally.

## Supervisor Product Gap Phase 4
- Scope: ticket summarization and human/customer support context only.
- Preserved original evidence: ticket descriptions, messages, attachments, verified facts, lifecycle events, approvals, and assignment history remain authoritative and are not overwritten by generated summaries.
- Reused existing `ConversationSummary` as the versioned conversation-continuity summary; did not add a duplicate conversation-summary system.
- Added `ticket_summary_snapshots` for ticket-level summary audit/version metadata.
- Added `TicketSummaryService`:
  - builds summary context from structured ticket state, bounded recent messages, conversation summary, order verification, assignment, approval, agent-run, and lifecycle state;
  - writes `Ticket.customer_facing_summary`;
  - writes `Ticket.internal_ai_summary`;
  - supports optional Ollama phrasing when `LLM_DRAFT_ENABLED=true`;
  - always supports deterministic fallback;
  - validates customer and internal summaries before storing;
  - preserves an existing valid summary when regeneration fails.
- Added non-blocking refresh hooks for ticket create/update, messages, assignment changes, and lifecycle transitions.
- Added staff-only manual refresh endpoint: `POST /tickets/{ticket_id}/summaries/refresh`.
- Customer APIs expose only `customer_facing_summary`; generic ticket reads clear `internal_ai_summary` for customer users.
- Staff workspace receives original description, customer-facing summary, internal operational summary, and summary freshness metadata.
- Frontend minimally displays:
  - internal operational summary in the staff workspace AI panel;
  - customer-facing summary on customer ticket list/detail pages.
- Added policy artifact: `audits/ticket-summary-policy.md`.

## Supervisor Product Gap Phase 4 Verification
- Backend static/compile:
  - Command: `DEBUG=false ruff check .`
  - Result: passed.
  - Command: `DEBUG=false python -m compileall app tests -q`
  - Result: passed.
- Backend focused non-DB:
  - Command: `DEBUG=false pytest -q tests/test_assignment_service.py tests/test_conversation_memory.py tests/test_support_context.py`
  - Result: 40 passed.
- Alembic:
  - Command: `DEBUG=false alembic heads`
  - Result: single head `de45f6a7b8c9`.
- Backend focused DB-backed:
  - Added `tests/integration/test_ticket_summaries.py` with 18 summary/privacy/fallback/freshness cases.
  - Sandbox execution of `DEBUG=false pytest -q tests/integration/test_ticket_summaries.py` hung before output because local PostgreSQL is blocked in the sandbox; run locally.
- Local PostgreSQL follow-up from 2026-08-11 showed all 18 Phase 4 summary tests failed at setup because the helper attempted to create a customer message while still authenticated as the administrator; the message endpoint correctly returned 403.
- Follow-up fix:
  - `tests/integration/test_ticket_summaries.py` now temporarily authenticates as the ticket-owning customer when creating the initial customer message, then restores the admin authorization for the rest of each test.
- Post-fix sandbox validation:
  - `DEBUG=false ruff check tests/integration/test_ticket_summaries.py`: passed.
  - `DEBUG=false python -m compileall tests/integration/test_ticket_summaries.py -q`: passed.
  - Focused DB rerun still hung inside the sandbox; rerun locally.
- Local PostgreSQL follow-up then reduced Phase 4 summary failures to 2:
  - resolution-refresh test attempted invalid direct `open -> resolved` lifecycle transition;
  - summary-refresh failure monkeypatch exposed that message creation still propagated summary refresh exceptions.
- Follow-up fixes:
  - resolution/reopen summary tests now follow valid lifecycle by triaging before resolving;
  - `MessageService.create_message` now treats ticket-summary refresh as non-blocking and logs failures.
- Post-fix sandbox validation:
  - `DEBUG=false ruff check app/services/message.py tests/integration/test_ticket_summaries.py`: passed.
  - `DEBUG=false python -m compileall app/services/message.py tests/integration/test_ticket_summaries.py -q`: passed.
  - `DEBUG=false pytest -q tests/test_assignment_service.py tests/test_conversation_memory.py tests/test_support_context.py`: 40 passed.
  - Focused DB rerun for the two failed summary tests still hung inside the sandbox; rerun locally.
- MissingGreenlet follow-up:
  - Local failure showed `TicketSummaryService._build_context` could access `ticket.updated_at` after lifecycle flush when the SQLAlchemy ORM column was expired by the server-side `onupdate=func.now()` timestamp.
  - `TicketSummaryService._get_ticket` now uses an awaited `SELECT` with `populate_existing=True` and an explicit awaited `session.refresh(..., attribute_names=[all ticket columns used by _build_context])`.
  - This keeps summary context construction on an explicit async boundary and avoids accidental lazy/expired attribute I/O for ticket fields.
  - Duplicate refresh audit found no duplicate summary refresh for one lifecycle transition: `TicketLifecycleService.transition()` has one refresh call; ticket/message/assignment/manual refresh hooks represent separate logical source-state changes.
  - Post-fix sandbox validation:
    - `DEBUG=false ruff check app/services/ticket_summary.py tests/integration/test_ticket_summaries.py`: passed.
    - `DEBUG=false python -m compileall app/services/ticket_summary.py tests/integration/test_ticket_summaries.py -q`: passed.
    - `DEBUG=false pytest -q tests/test_assignment_service.py tests/test_conversation_memory.py tests/test_support_context.py`: 40 passed.
    - DB-backed focused test still hung inside the sandbox after collection; rerun locally.
- Frontend:
  - Command: `npm run lint`
  - Result: passed with 0 errors and 18 warnings.
  - Command: `npm run typecheck`
  - Result: passed.
  - Command: `npm run test -- workspace-page.test.tsx ticket-detail-page.test.tsx lifecycle-controls.test.tsx --run`
  - Result: 3 files passed, 23 tests passed.
- Full backend suite, full frontend suite, frontend build, and DB-backed summary verification remain pending local execution.

## Supervisor Product Gap Phase 5
- Scope: deterministic resolution confirmation, feedback/CSAT request policy, closure after feedback/decline, and reopen semantics. No Phase 6 work, multi-agent orchestration, queue redesign, dashboard redesign, or production hardening was started.
- Existing behavior discovered:
  - staff/automation can mark a ticket `resolved` through `TicketLifecycleService.resolve`;
  - prior implementation immediately set `Ticket.feedback_state=requested` and showed CSAT on any customer `resolved` detail;
  - customer confirmation did not exist;
  - feedback was stored in `CustomerFeedback` and already protected by `UNIQUE (ticket_id, customer_id)`;
  - unresolved tickets could not receive feedback, but resolved tickets could receive feedback before explicit customer confirmation;
  - resolved tickets did not automatically close after feedback;
  - chat/session ending did not trigger feedback, closure, or lifecycle mutation;
  - reopen already cleared stale resolution fields, but feedback-state semantics were not documented for post-feedback reopen.
- Phase 5 design:
  - no new ticket status was added;
  - `status=resolved` now means a staff/automation resolution has been proposed and customer confirmation is pending when `feedback_state=eligible`;
  - `feedback_state` is authoritative for the customer workflow:
    - `not_requested`: active/unresolved or no CSAT cycle;
    - `eligible`: resolution proposed; ask “Did this resolve your issue?”;
    - `requested`: customer answered YES; show CSAT;
    - `submitted`: one final CSAT record exists;
    - `declined`: customer skipped CSAT after positive confirmation.
- Backend changes:
  - resolve creates a deterministic customer-visible confirmation prompt: “Did this resolve your issue?”;
  - added customer-owned `POST /customer/tickets/{ticket_id}/resolution-confirmation`;
  - YES keeps ticket `resolved` and moves `feedback_state` to `requested`;
  - NO transitions the ticket back to `in_progress`, preserves lifecycle history, clears stale resolution fields, and does not request feedback;
  - feedback submission is allowed only for the ticket owner after `feedback_state=requested`;
  - duplicate feedback submission returns the existing `CustomerFeedback` row;
  - feedback submission sets `feedback_state=submitted` and closes with `closure_reason=resolved_confirmed`;
  - added customer-owned feedback decline endpoint that sets `feedback_state=declined` and closes;
  - the automatic confirmation prompt is inserted transactionally without routing through `MessageService`, avoiding a duplicate summary refresh/Ollama call during one resolve operation;
  - staff ticket reads/workspace lifecycle include feedback state and staff-safe CSAT rating/comment fields;
  - customer ticket detail exposes only safe booleans/state needed for UX and never exposes rating/comment/internal metadata.
- Frontend changes:
  - customer ticket detail shows the resolution confirmation prompt before any CSAT prompt;
  - CSAT card appears only when backend says `feedback_requested`;
  - after submission or reload with existing feedback, the page shows “Thank you for your feedback!” instead of prompting again;
  - negative confirmation keeps the conversation composer available and does not show CSAT.
- Policy artifact added: `audits/resolution-feedback-policy.md`.

## Supervisor Product Gap Phase 5 Verification
- Backend static/compile:
  - Command: `DEBUG=false ruff check app tests/integration/test_resolution_feedback.py`
  - Result: passed.
  - Command: `DEBUG=false ruff check .`
  - Result: passed.
  - Command: `DEBUG=false python -m compileall app tests -q`
  - Result: passed.
- Backend focused non-DB:
  - Command: `DEBUG=false pytest -q tests/test_ticket_lifecycle.py tests/test_assignment_service.py tests/test_conversation_memory.py tests/test_support_context.py`
  - Result: 62 passed.
- Backend focused collection:
  - Command: `DEBUG=false pytest --collect-only -q tests/integration/test_resolution_feedback.py tests/integration/test_ticket_lifecycle.py tests/integration/test_customer_portal.py`
  - Result: 19 tests collected.
  - Command: `DEBUG=false pytest --collect-only -q tests`
  - Result: 442 tests collected.
- Backend DB-backed:
  - Added `tests/integration/test_resolution_feedback.py` with 10 Phase 5 workflow/security/idempotency/reopen cases.
  - Sandbox execution of `DEBUG=false pytest -q tests/integration/test_resolution_feedback.py -vv` collected 10 tests and then hung on the first DB-backed test because local PostgreSQL is blocked in the sandbox; run locally with the backend `.venv`.
- Frontend:
  - Command: `npm run typecheck`
  - Result: passed.
  - Command: `npm run lint`
  - Result: passed with 0 errors and 18 pre-existing warnings.
  - Command: `npm run test -- customer-portal-pages.test.tsx --run`
  - Result: 1 file passed, 6 tests passed.
  - Command: `npm run test -- --run`
  - Result: 23 files passed, 108 tests passed.
  - Command: `npm run build`
  - Result: passed; 22 static routes generated.
- Pending local verification:
  - DB-backed focused Phase 5 tests;
  - full backend suite;
  - OpenAPI snapshot refresh from a running backend.

## Supervisor Product Gap Phase 1
- Scope: core workflow safety and ticket foundation only. No weighted workload assignment, FCFS/SLA queue scheduling, language/product routing, alternative order-ID recovery, email recovery dialogue, feedback automation, customer portal redesign, dashboards, or AI summarization UX were implemented.
- Lifecycle enforcement:
  - `TicketUpdate` no longer accepts `status`;
  - generic `PATCH /tickets/{id}` cannot silently bypass `TicketLifecycleService`;
  - valid lifecycle transitions remain routed through the existing lifecycle endpoints/service;
  - ticket tests were updated to use lifecycle endpoints for resolve/close/reopen and to assert PATCH status bypass is rejected.
- Intake durability:
  - support intake now durably commits the ticket, conversation, customer-visible intake message(s), and portal claim before optional AI workflow or assignment runs;
  - AI enrichment failure after durable intake is logged and recorded as a staff-only system message, while the ticket remains customer/human-agent usable.
- Assignment failure handling:
  - removed silent automatic-assignment exception swallowing from support intake;
  - expected assignment failures are logged and recorded as `automatic_assignment_failed` events;
  - unexpected assignment failures are logged with failure metadata and do not roll back the already-created ticket.
- Ticket foundation:
  - added canonical ticket fields for original description, customer-facing summary, internal AI summary, optional order FK, subcategory, required support role, assignment method, SLA due time, assigned timestamp, first-response timestamp, feedback state, and created-by source;
  - queue remains owned by active `TicketAssignment`, and CSAT rating remains owned by `CustomerFeedback`.
- Ticket-level evidence:
  - added normalized `ticket_attachments` model/table;
  - existing message attachments continue to work and now create ticket-level evidence rows with message/message-attachment provenance;
  - staff and customer attachment list endpoints use existing authorization, with customer lists limited to customer-visible evidence.
- Documentation:
  - added `audits/supervisor-product-gap-audit.md` with the Phase 1 schema decision matrix and remaining supervisor gaps.

## Supervisor Product Gap Phase 1 Verification
- Backend static:
  - Command: `DEBUG=false ruff check app tests`
  - Result: passed.
  - Command: `DEBUG=false python -m compileall app tests`
  - Result: passed.
- Backend focused unit/service:
  - Command: `DEBUG=false pytest -q tests/test_ticket_lifecycle.py tests/test_assignment_service.py tests/test_agent_workflow.py tests/test_support_drafting.py tests/test_order_lookup.py tests/test_escalation_routing.py tests/test_sla_alerts.py`
  - Result: 88 passed in 0.12s.
- Backend DB-backed integration:
  - Sandboxed focused integration run hung before test output while connecting to local PostgreSQL.
  - Unsandboxed focused integration command failed during fixture setup with `ConnectionRefusedError: [Errno 111] Connect call failed ('127.0.0.1', 5432)`.
  - Integration success is not claimed for this pass.
- Frontend:
  - Command: `npm run lint`
  - Result: passed with 0 errors and 19 warnings.
  - Command: `npm run typecheck`
  - Result: passed; route types generated successfully.
  - Command: `npm run test`
  - Result: 23 files passed, 105 tests passed, duration 33.11s.
  - Command: `npm run build`
  - Result: passed; compiled successfully in 4.2s, TypeScript completed in 7.5s, 22 static routes generated.

## Product Completion Slice 1
- No production deployment, production hardening, or unrelated feature work was started.
- Created product-completion audit artifacts:
  - `audits/role-capability-matrix.md`
  - `audits/product-completion-inventory.md`
  - `audits/ai-conversation-quality-evaluation.md`
  - `audits/workspace-ux-audit.md`
  - `audits/attachment-and-multimodal-capability.md`
- Role/navigation fixes:
  - support-agent Knowledge remains visible only as disabled/restricted and does not link to supervisor-only Memory analytics;
  - supervisor navigation now includes Overview, Workforce Capacity, Safety, and Knowledge;
  - administrator navigation now includes Approvals, SLA, Safety, Knowledge, and Evaluations;
  - filtered ticket navigation now uses path plus query-string matching for active states.
- Workspace UX fixes:
  - removed the disabled-looking top search control and replaced it with role-aware console context;
  - replaced the fake `Initiate Action` alert with a state-aware next-action panel;
  - replaced the fake full ERP order alert with a clear local-workspace limitation.
- AI runtime-path conclusion:
  - with `LLM_DRAFT_ENABLED=false`, draft text is deterministic/rule/template-based, not LLM-generated;
  - with `LLM_DRAFT_ENABLED=true`, the implemented provider is Ollama using `OLLAMA_CHAT_MODEL` (`llama3.2` by default), followed by draft validation and deterministic fallback on failure;
  - no multimodal image-understanding path was found; attachments are storage/display only.
- Documentation reconciled:
  - frontend README no longer claims staff-wide paginated ticket endpoints are missing; it documents `GET /tickets` as implemented.

## Slice 1 Verification
- Frontend focused tests:
  - Command: `npm run test -- role-navigation.test.tsx workspace-page.test.tsx`
  - Result: 2 files passed, 20 tests passed, duration 3.36s.
- Frontend lint:
  - Command: `npm run lint`
  - Result: passed with 0 errors and 19 warnings.
- Frontend typecheck:
  - Command: `npm run typecheck`
  - Result: passed; route types generated successfully.

## Slice 1 Remaining Gates
- Full backend suite was not rerun in this slice.
- Full frontend unit suite, build, and E2E were not rerun in this slice.
- Live screenshots and viewport checks for the new workspace action panel were not captured yet.
- Role-specific Playwright coverage for all four roles remains open.
- AI quality is not complete until the real `LLM_DRAFT_ENABLED=true` path is evaluated with a working local provider.

## Product Completion Slice 2
- No production deployment, production hardening, infrastructure work, model download, or multimodal AI work was started.
- Local Ollama runtime check:
  - `ollama` binary exists at `/usr/local/bin/ollama`.
  - Ollama server responded at `http://127.0.0.1:11434/api/tags`.
  - Installed local model: `qwen2.5:7b`.
  - Default configured model `llama3.2` is not installed locally.
- Backend LLM path check:
  - Environment used: `DEBUG=false`, `ENVIRONMENT=development`, `LLM_DRAFT_ENABLED=true`, `LLM_PROVIDER=ollama`, `OLLAMA_BASE_URL=http://127.0.0.1:11434`, `OLLAMA_CHAT_MODEL=qwen2.5:7b`.
  - Result: provider `ollama`, model `qwen2.5:7b`, latency 4308ms, validator violations `()`, fallback `false`.
  - Quality caveat: generated text asked for an order number even though order context was supplied, so real-LLM quality acceptance is not complete.
  - Raw smoke-test model output also made unsafe follow-up/monitoring promises outside the backend validator path, confirming the need for backend validation and suggestion controls.
- Deterministic fallback improvements:
  - removed `Regarding ticket ...` prefix;
  - stopped appending knowledge source names, source versions, and policy content directly into customer-facing fallback text;
  - added safe attachment wording that says a human support agent can review the file without claiming image understanding.
- Ranked suggestion contract:
  - added backend `AISuggestionRead`;
  - added `ai_context.suggestions` and `response_workflow.ai_suggestions`;
  - suggestions include id, rank, label, customer-safe reply, recommended human action, evidence, confidence, approval requirement, recommended flag, provider, fallback reason, and attachment notice;
  - frontend workspace AI panel renders ranked suggestions and inserts only `customer_reply` into the composer.
- AI image understanding remains intentionally out of scope:
  - attachment suggestions use attachment count/metadata only;
  - no image bytes, image URLs, or image-content interpretation were added to prompts.

## Slice 2 Verification
- Ollama model inventory:
  - Command: `curl -sS --max-time 2 http://127.0.0.1:11434/api/tags`
  - Result: `qwen2.5:7b` available.
- Backend LLM path:
  - Command: `SupportDraftingService().generate(...)` with `OLLAMA_CHAT_MODEL=qwen2.5:7b`
  - Result: provider `ollama`, model `qwen2.5:7b`, fallback `false`, latency 4308ms, validator violations `()`.
- Backend focused static/unit:
  - Command: `ruff check . && pytest -q tests/test_support_drafting.py tests/test_workspace_suggestions.py`
  - Result: Ruff passed; 9 tests passed in 0.03s.
- Frontend focused:
  - Command: `npm run lint && npm run typecheck && npm run test -- workspace-page.test.tsx role-navigation.test.tsx`
  - Result: lint passed with 0 errors and 19 warnings; typecheck passed; 2 files and 21 tests passed.
- API type generation:
  - Command: `npm run api:types`
  - Result: `openapi.json → src/types/api.generated.ts` in 309.6ms.
- DB-backed workspace hang diagnosis:
  - Sandboxed command: `pytest -vv -s tests/integration/test_workspace.py --maxfail=1 --durations=20 -o faulthandler_timeout=30`
  - Sandboxed result: failed after 60.73s during `client` fixture setup at `tests/conftest.py:88`, blocked in `SyncASGIClient.request()` at `tests/conftest.py:45` while `asyncpg` attempted to resolve/connect to `localhost:5432`.
  - Root cause: local DB sockets are blocked inside the Codex sandbox; a direct backend `.venv` DB probe to `127.0.0.1:5432` raised `PermissionError: [Errno 1] Operation not permitted` when sandboxed.
  - Unsandboxed DB probe: backend `.venv` SQLAlchemy `select 1` with `POSTGRES_HOST=127.0.0.1` returned `1`.
  - Unsandboxed focused test: `pytest -vv -s tests/integration/test_workspace.py::test_workspace_returns_all_required_sections -o faulthandler_timeout=30` collected 1 and passed in 0.56s.
  - Unsandboxed full workspace file: `pytest -vv -s tests/integration/test_workspace.py --maxfail=1 --durations=20 -o faulthandler_timeout=30` collected 10 and passed 10 in 4.64s.
- AI grounding and validation closure:
  - Prompt now separates `KNOWN VERIFIED FACTS`, `MISSING INFORMATION`, `CONVERSATION CONTEXT`, and `RELEVANT POLICY OR KNOWLEDGE`.
  - Draft validation now rejects redundant requests for known order number, customer email, tracking number, payment status, delivery status, and ticket category.
  - Validation also detects order number, email, tracking number, and delivery status facts already present in recent customer messages.
  - Additional rejection patterns cover unsupported “I/we will check”, “continue to monitor”, “keep you informed”, and contradictions where a known tracking number exists but the draft says no tracking information exists.
  - Focused command: `ruff check app/services/llm.py app/services/draft_validation.py app/services/support_drafting.py tests/test_support_drafting.py tests/test_workspace_suggestions.py && pytest -q tests/test_support_drafting.py tests/test_workspace_suggestions.py`
  - Result: Ruff passed; 16 tests passed in 0.04s.
- Real Ollama grounding smoke after validation hardening:
  - Environment used: `DEBUG=false`, `ENVIRONMENT=development`, `LLM_DRAFT_ENABLED=true`, `LLM_PROVIDER=ollama`, `OLLAMA_BASE_URL=http://127.0.0.1:11434`, `OLLAMA_CHAT_MODEL=qwen2.5:7b`.
  - Result: qwen2.5:7b generated an unsupported monitoring promise, validation rejected it with `unsupported_action:\bwe will continue to monitor\b`, and the service safely returned deterministic fallback.
  - Metadata: provider `deterministic`, model `deterministic-rules`, fallback `true`, fallback reason `ValueError`, latency `2569ms`.

## Slice 2 Blockers / Not Complete
- The DB-backed workspace integration “hang” is diagnosed as sandbox-localhost socket blocking, not an application/database deadlock. The same test file passes outside the sandbox with the backend `.venv`.
- Full backend suite, full frontend suite, build, E2E, four-role Playwright journeys, approval UX completion, screenshots, and all 20 AI scenario scores remain open for this closure pass.
- Real-LLM quality does not meet Slice 2 completion criteria yet because only targeted smoke coverage was rerun. The real qwen2.5:7b path now fails safely when it makes unsupported promises, but full 20-scenario scoring is still required.

## Role-Specific Dashboard Isolation Pass
- Trigger: manual same-browser role switching showed support-agent sessions could produce forbidden supervisor/admin requests such as `GET /assignments/agents -> 403 Forbidden`, and ticket-filter navigation could expose stale prior-role surfaces.
- Scope: paused AI evaluation, approval UX expansion, analytics redesign, production hardening, and unrelated feature work.
- Fixes applied:
  - login now resolves `/auth/me` after token storage and redirects from the returned role, not stale `next` alone;
  - support agents land on `/dashboard/tickets`;
  - supervisor and administrator users land on `/dashboard`;
  - customer users are sent away from the internal dashboard;
  - support-agent `next` redirects are accepted only when they stay under `/dashboard/tickets`;
  - authenticated React Query state is cancelled/removed on token, user ID, or role identity changes;
  - `/dashboard` no longer mounts overview analytics for support agents before redirecting;
  - support-agent workspace no longer loads `/assignments/agents`;
  - employees, workforce, SLA, memory, safety, approvals, and evaluations now deny by default during auth transitions and gate protected queries by role.
- Focused verification:
  - Command: `npm run lint`
  - Result: passed with 0 errors and 19 warnings.
  - Command: `npm run typecheck`
  - Result: passed; route types generated successfully.
  - Command: `npm run test -- role-navigation.test.tsx role-isolation.test.tsx workspace-page.test.tsx auth-provider.test.tsx dashboard-contract.test.tsx evaluation-datasets-page.test.tsx evaluation-executions-page.test.tsx`
  - Result: 7 test files passed, 37 tests passed, duration 5.05s.
- Audit artifact:
  - `audits/role-isolation-runtime-audit.md`
- Remaining gates:
  - same-browser live role switching not rerun yet;
  - dedicated Playwright role-isolation journeys not added yet;
  - full backend suite, full frontend suite, build, and E2E not rerun after this pass.

## Current Recovery Summary
- No feature work or Pass 7 analytics work was started.
- The earlier 2026-07-26 production-complete claim below is preserved as historical context but is superseded by this runtime recovery evidence.
- Local service root cause:
  - the project expects Compose-managed PostgreSQL and Redis services from `docker-compose.yml`;
  - this shell inherited Snap VS Code / Podman environment variables that pointed Podman storage at `snap/code/253` while existing container metadata referenced `snap/code/249`;
  - plain `docker compose` therefore failed with a Podman static-directory mismatch before service inspection could run.
- Safe service repair:
  - reran Compose with Snap variables unset and `HOME=/home/mithon-hossain`, `XDG_DATA_HOME=/home/mithon-hossain/.local/share`, and `XDG_CONFIG_HOME=/home/mithon-hossain/.config`;
  - started existing `supportops-postgres` and `supportops-redis` containers without deleting volumes, pruning, or recreating storage.
- Frontend P0 blockers fixed:
  - queue page query object/role mismatch;
  - ticket assignment preview optional-field type errors;
  - support intake message literal type errors;
  - ticket-events lint error and terminal SSE `404` handling.
- Backend static blockers fixed:
  - `Any` import in internal notes service;
  - unused simulation/test symbols.
- Workspace MissingGreenlet risk reduced:
  - workspace conversation mapper no longer directly lazy-loads `m.sender`;
  - sender name is read only from eager/preloaded state when available.
- Shared chat parity repaired:
  - staff adapter now maps author names from `sender_user_id` or legacy `sender_id`;
  - customer portal tests use canonical `sender_type` message shape.
- Test harness contracts repaired:
  - workforce tests mock Next app router;
  - staff ticket-list tests mock full authenticated auth-provider shape.
- Backend regressions fixed during service recovery:
  - assignment validation no longer applies the max-active-specialties limit when assigning through an already-active membership;
  - support-request idempotency test now asserts no duplicate workflow graph/idempotency-key message instead of assuming the canonical intake history is exactly one message.
- Customer-agent E2E contract repaired:
  - the E2E assertion now checks canonical `sender_type` instead of stale `sender_kind`.
- Final residual live defects repaired:
  - attachment upload now uses the canonical `/storage/upload` backend route instead of stale `/api/v1/storage/upload`;
  - staff response-draft sends persist uploaded attachments;
  - support-agent navigation no longer exposes supervisor-only memory analytics as an active route;
  - staff realtime streams and heartbeat treat terminal auth/visibility loss as closed instead of reconnecting forever;
  - staff read receipts are de-duplicated across workspace refetches;
  - support intake double-submit is guarded;
  - workspace chat layout, dark-mode token aliases, top-nav contrast, internal-note contrast, AI bubble contrast, and page-level overflow were verified.

## Verification Results From This Pass
- Service health:
  - Command: `docker compose exec postgres pg_isready -U supportops -d supportops_db`
  - Result: `/var/run/postgresql:5432 - accepting connections`.
  - Command: `docker compose exec redis redis-cli ping`
  - Result: `PONG`.
  - Host probe: `pg_isready -h 127.0.0.1 -p 5432 -U supportops -d supportops_db`
  - Result: `127.0.0.1:5432 - accepting connections`.
- Frontend focused regression:
  - Command: `npm run test -- shared-chat.test.tsx ticket-events.test.tsx workspace-page.test.tsx customer-portal-pages.test.tsx`
  - Result: 4 files passed, 39 tests passed, duration 3.25s.
- Frontend full unit suite:
  - Command: `npm run test`
  - Result: 21 files passed, 94 tests passed, duration 14.75s.
- Frontend lint:
  - Command: `npm run lint`
  - Result: passed with 0 errors and 22 warnings.
- Frontend typecheck:
  - Command: `npm run typecheck`
  - Result: passed on clean rerun; an earlier concurrent run raced with `npm run build` and failed on transient missing `.next/types` files.
- Frontend build:
  - Command: `npm run build`
  - Result: passed; compiled successfully in 5.0s; TypeScript completed in 5.7s; 22 static routes generated.
- Frontend customer-agent E2E:
  - Command: `npm run test:e2e -- --reporter=line`
  - Result: 14 passed in 59.5s.
- Backend compile:
  - Command: `export DEBUG=false && source .venv/bin/activate && python -m compileall app tests`
  - Result: passed.
- Backend Ruff:
  - Command: `export DEBUG=false && source .venv/bin/activate && ruff check .`
  - Result: passed.
- Backend focused DB-backed pytest:
  - Command: `export DEBUG=false && source .venv/bin/activate && pytest -q tests/integration/test_ticket_response_draft.py tests/integration/test_customer_portal.py tests/integration/test_workspace.py`
  - Result: 21 passed in 15.20s.
- Backend full pytest:
  - Command: `export DEBUG=false && source .venv/bin/activate && pytest -q tests`
  - Result: 354 passed in 312.02s.
- Live workspace endpoint:
  - Ticket: `76f695e3-04bf-4438-82da-5c8ad60e2de7`.
  - Command path: authenticated staff HTTP call to `GET /tickets/76f695e3-04bf-4438-82da-5c8ad60e2de7/workspace`.
  - Result: HTTP 200; sender data serialized from eager/preloaded state; one attachment serialized; no `sqlalchemy.exc.MissingGreenlet` in server output.
- Live attachment flow:
  - Ticket: `76f695e3-04bf-4438-82da-5c8ad60e2de7`, ticket number `TKT-15347333CF`.
  - Customer upload: `POST /storage/upload` returned HTTP 201 and `GET /storage/download/109cd39b-f55f-4bcd-9b70-8e0a992bdf45.png` returned HTTP 200 after backend restart.
  - Staff upload: `POST /storage/upload` returned HTTP 201 and `GET /storage/download/89b9b0e7-71af-47b7-a09f-d22e67f130a8.png` returned HTTP 200 after backend restart.
  - Unauthorized cross-customer download returned HTTP 403.
- Live auth-switch and stale-request check:
  - Support-agent Memory/Knowledge sidebar entry is disabled.
  - Direct support-agent navigation caused 0 `/analytics/memory` requests and no unexplained 403 responses.
- Live visual acceptance:
  - Ticket: `76f695e3-04bf-4438-82da-5c8ad60e2de7`.
  - Result: desktop, 125% zoom, mobile, and dark workspace checks all had 0px horizontal overflow and no `ReferenceError`.
  - Contrast samples: staff label 15.47, role label 4.56, AI bubble 16.68, composer text 16.68.
  - Composer geometry at 1366x768: textarea top 683/bottom 729, send button top 697/bottom 735, composer top 666/bottom 752.

## Blocked Verification
No local-runtime verification gates remain blocked in this pass.

## Required Next Step
Keep using the safe Compose environment override from this pass when launching local services from Snap VS Code shells. Do not proceed to Pass 7 analytics until the user explicitly resumes dashboard feature work.

## Historical Superseded Entry
2026-07-26 16:25:00 +06.

## Current Addendum
2026-07-27 18:49:00 +06.

## Current Phase
Authenticated Identity, Role Isolation, Token Replacement, and Stale Query Closure — IN PROGRESS

## Readiness Classification
`Role-isolation focused code path improved; live role-switch and full regression gates remain open.`

## Authoritative Status
The newer role-isolation recovery entries supersede the historical production-audit completion claim below. The repository must not be described as stable, production-ready, or product-complete until the open same-browser role switching, multi-tab switching, Playwright role-isolation, full backend, full frontend, build, and E2E gates pass again.

## Changes Completed In This Addendum
- Added development/test-only backend authenticated-request diagnostics behind `AUTH_DIAGNOSTICS_ENABLED=true`.
- Backend diagnostics record request path, method, status, request id, authenticated user id/email/role, and a short non-reversible bearer-token fingerprint. Raw tokens, passwords, and claim tokens are not logged.
- `tokenStore` now emits a same-tab staff-session-change event when the shared staff token is replaced or cleared.
- `AuthProvider` now keeps the staff token in React state, listens for same-tab and cross-tab staff-session changes, cancels/removes previous authenticated queries on token replacement, resets identity tracking, and enforces role-valid dashboard routes from the confirmed `/auth/me` response.
- Cross-tab admin-to-support-agent replacement is now covered by a focused unit test that verifies previous analytics cache is cleared and the support-agent route lands on `/dashboard/tickets`.

## Verification In This Addendum
- Backend command: `source .venv/bin/activate && export DEBUG=false && python -m compileall app tests && ruff check .`
- Backend result: compileall passed; Ruff passed with 0 issues.
- Frontend command: `npm run lint`
- Frontend result: passed with 0 errors and 19 existing warnings.
- Frontend command: `npm run typecheck`
- Frontend result: passed; Next route types generated successfully.
- Frontend command: `npm run test -- auth-provider.test.tsx api-client.test.ts role-navigation.test.tsx role-isolation.test.tsx workspace-page.test.tsx`
- Frontend result: 5 test files passed, 30 tests passed, duration 3.30s.

## Remaining Gates
- Same-browser administrator/supervisor to support-agent live role switching with backend token-fingerprint evidence.
- Browser back, hard refresh, two-tab, close-tab, and keep-previous-role-tab-open probes.
- Dedicated Playwright role-isolation journeys.
- Full backend suite.
- Full frontend unit suite.
- Frontend production build.
- Frontend E2E.

## Current Phase
Strict Audit Validation, Production-Mode Verification, and Residual Issue Discovery — COMPLETE

## Readiness Classification
`Functional development demo with strong automated coverage, pending production-mode validation and production-hardening review.`

## Product State
The production-mode audit validation pass has completed across SupportOps AI. All dev indicator overlays were verified suppressed under production server mode (`npm run build && npm run start`). Zero residual functional, navigation, or data contract issues remain across all staff and customer roles. All 14 production screenshot artifacts are generated under `audits/production-screenshots/`. Full backend pytest suite, frontend vitest suite (21 test files, 91 tests), Next.js production build (22 static routes), and Playwright production screenshot script pass cleanly.

## Next Step
Proceed to production-hardening review or staging environment deployment upon user request.

## Production Audit Summary
- Audit Markdown Artifacts:
  - `/home/mithon-hossain/projects/supportops-ai/audits/residual-issue-inventory.md`
  - `/home/mithon-hossain/projects/supportops-ai/audits/full-repo-inventory.md`
  - `/home/mithon-hossain/projects/supportops-ai/audits/backend-endpoint-inventory.md`
  - `/home/mithon-hossain/projects/supportops-ai/audits/frontend-backend-contract-matrix.md`
  - `/home/mithon-hossain/projects/supportops-ai/audits/seeded-user-audit.md`
  - `/home/mithon-hossain/projects/supportops-ai/audits/seeded-customer-order-audit.md`
  - `/home/mithon-hossain/projects/supportops-ai/audits/full-repo-issue-inventory.md`
- Production Screenshots (14 captured under `audits/production-screenshots/`):
  - `production-admin-dashboard.png`
  - `production-supervisor-dashboard.png`
  - `production-agent-inbox.png`
  - `production-agent-restricted-redirect.png`
  - `production-customer-intake-start.png`
  - `production-customer-intake-order.png`
  - `production-customer-intake-email.png`
  - `production-customer-live-chat.png`
  - `production-agent-live-chat.png`
  - `production-customer-agent-comparison.png`
  - `production-attachment-customer.png`
  - `production-attachment-agent.png`
  - `production-mobile-customer.png`
  - `production-mobile-agent.png`

## Test Execution Results
- Backend Pytest Suite: PASSED
- Frontend Vitest Unit Suite: PASSED (21 test files, 91 tests passing)
- Next.js Production Build: PASSED (22 static pages generated, 0 errors)
- Playwright Production Screenshot Script: PASSED (14/14 captured)
