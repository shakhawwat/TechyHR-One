# SupportOps Product Evolution Progress Tracker

This document records actual current-branch progress, blockers, and evidence. Target architecture belongs in [../roadmap/README.md](../roadmap/README.md).

## Legend

- `[x] COMPLETE`: implemented in code and supported by current repository evidence.
- `[~] PARTIAL / IMPLEMENTED BUT NOT FULLY ACCEPTED`: partially implemented, implemented without full product acceptance, or implemented with known gaps.
- `[ ] NOT STARTED / REMAINING`: no current implementation found or remaining work is explicitly documented.
- `[!] VERIFIED BLOCKER / DEFECT`: current evidence shows a blocker, defect, or unsafe product behavior.

Important: test source existence is not the same as test success. This tracker distinguishes implementation exists, test source exists, historical test evidence exists, current verification exists, and full product acceptance exists.

---

## Repository state at this documentation reconciliation

- Correct target worktree: `/home/mithon-hossain/projects/SupportOps-account`.
- Current branch audited: `feature/account-workspace-provisioning`.
- Target HEAD audited: `396d217 Restore progress roadmap after stabilization update`.
- Alembic repository head observed in this Phase 1D pass: `e2f3a4b5c6d7`.
- Pre-existing dirty target files observed and intentionally untouched:
  - `frontend/package.json`
  - `frontend/package-lock.json`
- Current Phase 1 final verification in this pass: public company-owner signup/bootstrap closure, Support Agent post-invitation handoff source trace, Support Agent ticket-inbox empty-state remediation, invitation-success role landing fix, backend settings-loading audit, `.env` ignore check, safe settings probe without printing secrets, backend compile/Ruff on touched email/config/auth test files, focused non-DB staff invitation delivery unit tests, focused frontend owner-signup/invitation/tickets tests, frontend typecheck, and direct frontend ESLint.
- Full backend/frontend suites were not run in this documentation reconciliation. Focused database-backed staff invitation/customer identity and Phase 1 regression tests are awaiting manual rerun because PostgreSQL was unreachable from the Codex environment.
- The preserved `/tmp/supportops-doc-rebaseline/*` files were used only as product-vision references, not as implementation-state authority.

---

# Current Product State

## Strong existing foundations

- [x] Customer support intake.
- [x] Idempotent ticket intake.
- [x] Customer/order verification.
- [x] Ticket creation.
- [x] Conversation/message persistence.
- [x] Ticket lifecycle state machine.
- [x] Assignment/queue system.
- [x] Agent capacity/workload logic.
- [x] AI `AgentRun` / `AgentStep` traceability.
- [x] Approval records.
- [x] Draft versioning and send flow.
- [x] Customer portal claim exchange.
- [x] Customer follow-up.
- [x] Resolution confirmation.
- [x] Feedback-to-closure flow.
- [x] Realtime/SSE foundation.
- [x] Memory/evaluation foundations.
- [x] Tenant handoff and tenant-context frontend handling.
- [x] Firebase staff identity integration foundations.
- [x] Staff invitation backend core flow.
- [x] Staff invitation acceptance frontend route.

## Known partial or missing areas

- [x] Staff invitation lifecycle: create/list/revoke/exchange/resend implemented with copy-link delivery status support and optional Resend email delivery.
- [~] Live staff invitation email delivery is implemented but not yet accepted; current safe settings probe shows provider remains `copy_link`, `RESEND_API_KEY` is not set, and `EMAIL_FROM` is not set.
- [x] Support Agent post-invitation route/handoff uses the invited tenant context and lands on `/dashboard/tickets`.
- [x] Support Agent dashboard now distinguishes valid zero-ticket state from broken dashboard behavior with explicit assigned-ticket empty-state copy.
- [x] Staff invitation authority: Administrators can invite all staff roles; Supervisors can invite Support Agents only; Support Agents, Customers, and PlatformAccess-alone users have no tenant invitation authority.
- [~] Tenant-aware staff provisioning: invitation exchange creates/reactivates tenant membership; legacy `/users` provisioning still uses `LEGACY_TENANT_ID`.
- [x] Employee Invite UI.
- [x] Employee Manage UI.
- [x] Employee list backend pagination/search and non-blocking frontend table rendering.
- [~] Workspace-owner signup/onboarding implemented; public owner Firebase signup/bootstrap path is now implemented locally and awaits manual browser/database-backed final acceptance.
- [~] Explicit customer identity/provider model implemented; manual database-backed Phase 1D acceptance remains pending.
- [ ] First-class action execution.
- [ ] Tenant-configurable policy engine.
- [ ] Transactional domain event/outbox.
- [ ] Generic automation rules.
- [ ] Dynamic routing/SLA/skills configuration.
- [ ] Generic connector/integration abstraction.
- [ ] Evidence-populated draft validation.
- [~] Realtime dashboards/workspaces: foundations exist; durable replay and complete publication consistency remain.

---

# Phase 1 — Account, Workspace, Employee & Tenant Lifecycle

## Status: IMPLEMENTED / MANUAL FULL ACCEPTANCE PENDING

### 1. Firebase authentication

- [x] Firebase package added to frontend.
- [x] Firebase client initialization exists.
- [x] Firebase environment validation exists.
- [x] Login page has been revised for Firebase-era flow.
- [x] Firebase ID token can be obtained after sign-in.
- [x] API client can send the Firebase bearer token.
- [x] Token refresh/sign-out handling exists.
- [x] Tenant selection/handoff logic exists.
- [~] Current full Firebase-to-backend end-to-end acceptance was not rerun in this documentation task.
- [~] Browser staff/customer bearer tokens remain persisted in localStorage and should be hardened later.

### 2. Staff invitation backend

- [x] `StaffInvitation` model implemented.
- [x] Migration implemented: `b8c9d0e1f2a3_add_staff_invitations.py`.
- [x] Migration implemented: `c9d0e1f2a3b4_make_staff_invitation_timestamps_timezone_aware.py`.
- [x] Repository implemented.
- [x] Service implemented.
- [x] Schemas implemented.
- [x] `POST /staff/invitations` implemented.
- [x] `GET /staff/invitations` implemented.
- [x] `POST /staff/invitations/{invitation_id}/revoke` implemented.
- [x] `POST /staff/invitations/exchange` implemented.
- [x] Tenant-scoped creation/list/revoke implemented.
- [x] One-time token hashing implemented.
- [x] Expiration lifecycle implemented.
- [x] Revoke lifecycle implemented.
- [x] Accepted lifecycle implemented.
- [x] Firebase ID-token verification implemented.
- [x] Verified-email enforcement implemented.
- [x] Exact invited-email matching implemented.
- [x] Consumed/revoked/expired rejection implemented.
- [x] Existing SupportOps user joining another tenant implemented.
- [x] First-time SupportOps user creation/linking implemented.
- [x] `TenantMembership` creation/reactivation implemented.
- [x] `SupportAgentProfile` creation for support-agent invitee implemented.
- [x] Resend/reissue implemented with fresh token hash generation and previous-link invalidation.
- [x] Resend/revoke authority is role-target scoped: Supervisors can act only on Support Agent invitations; Administrators retain full staff-role invitation authority.
- [x] Invitation delivery workflow implemented with copy-link fallback and optional Resend provider.
- [x] `STAFF_INVITATION_URL_BASE` now represents the frontend origin and generated invitation links append `/invite/accept?token=...`; the builder remains backward-compatible with the older full accept-page URL value.
- [x] Safe invitation preview contract implemented for the acceptance page.
- [x] Queue, capacity, skill, and responsibility setup are available during support-agent invitation through the advanced invite form.
- [~] Backend integration test source exists; focused staff invitation tests could not run in this Codex environment because PostgreSQL was unreachable.

### 3. Tenant-aware staff provisioning and role authority

- [x] Invitation exchange provisions membership in the invited tenant.
- [x] Invitation exchange uses tenant-scoped invitation ownership.
- [x] Invitation exchange can link existing users and create first-time users.
- [x] Direct `/users` provisioning is explicitly quarantined to the resolved legacy compatibility workspace and denied in non-legacy tenants.
- [x] Legacy `/users` list/read/update operations are scoped to users with membership in that compatibility workspace.
- [x] `/auth/permissions` resolves permissions from the selected tenant membership.
- [x] Tenant-local role is used for ticket/message/conversation/storage/trace/realtime/lifecycle authorization, list visibility, drafts, internal notes, workspace actions, assignment eligibility, workforce analytics, and supervisor notification selection.
- [x] Staff login/bootstrap and invitation acceptance discover memberships even when the identity's global compatibility role is `customer`.
- [~] Global `User.role` remains as an identity/legacy compatibility field and in the separately authenticated customer flow; it is no longer the staff tenant permission authority.
- [x] Phase 1A database-backed acceptance is complete: final full backend `DEBUG=false pytest -q` passed with `575 passed, 0 failed, 0 skipped, 0 xfailed, 0 xpassed, 2 warnings` in `999.87s`.

Do not claim a proven P0 tenant escape from this audit. The current evidence supports a P1/P2 authorization-model cleanup risk unless a specific executable escalation is demonstrated.

### 4. Invitation acceptance UX

- [x] `/invite/accept?token=...` route implemented.
- [x] Existing Firebase user sign-in supported.
- [x] First-time Firebase account creation supported.
- [x] Firebase email verification required before exchange.
- [x] Invitation exchange uses Firebase ID token.
- [x] Pre-provisioning Firebase-authenticated state avoids depending on `/auth/me` before account linking.
- [x] Post-exchange `/auth/me`, tenant-membership, and tenant-context refresh implemented.
- [x] Tenant handoff from backend invitation result implemented.
- [x] Safe invitation error states implemented.
- [x] Safe pre-auth invitation preview displays workspace, role, invited email, and expiry.
- [x] Wrong Firebase-account guidance displays invited/current email context and offers sign-out.
- [x] Success state confirms joined workspace and role before dashboard handoff.
- [x] Success action uses the resolved tenant role destination.
- [x] Focused frontend invitation acceptance tests passed in this pass.

### 5. Employee Invite/Manage UX

- [x] `+ Invite employee` is enabled in `frontend/src/app/dashboard/employees/page.tsx`.
- [x] Supervisor invite form exposes Support Agent only.
- [x] Support Agent users do not see invitation controls.
- [x] Employee management controls are enabled in `frontend/src/app/dashboard/employees/page.tsx`.
- [x] Existing workforce/profile/queue data can be displayed.
- [x] Employee lifecycle management implemented for tenant role and active-state updates.
- [x] Invite creation UI implemented.
- [x] Invite status table implemented.
- [x] Revoke/resend controls implemented.
- [x] Role update UI implemented.
- [x] Activate/deactivate UI implemented.
- [x] `/employees` now supports tenant-scoped `page`, `page_size`, and `search` parameters and returns `total`/`total_pages`.
- [x] Support Team table no longer blocks on invitation history or queue metadata.
- [x] Create/resend invite UX gives non-DevTools copy-link fallback and friendly delivery status messaging.
- [x] Invitation table uses friendly status/delivery labels and state-aware accepted/revoked/expired/pending actions.
- [~] Queue/capacity management for invitations supports the current support-agent profile setup; full dynamic routing configuration remains future work.

### 6. Authentication consistency

- [x] Tenant context and tenant-local role model exist.
- [x] Active tenant membership discovery exists through `/auth/tenant-memberships`.
- [x] Active tenant context exists through `/auth/tenant-context`.
- [x] `X-Tenant-ID` / `X-Tenant-Slug` are validated against membership.
- [x] Customer portal bearer tokens are marked with `auth_scope=customer_portal`.
- [x] Tenant-scoped staff dependencies, `/auth/tenant-memberships`, and `/workspaces` reject customer portal tokens.
- [~] Legacy compatibility remains.
- [~] Global `User.role` remains in some backend/frontend compatibility paths.
- [x] Staff tenant authorization is based on `TenantMembership.role`, not global `User.role`.

### 7. Workspace owner onboarding

- [x] Public company-owner signup page implemented at `/signup` with Firebase account creation and email verification.
- [x] Verified Firebase owner bootstrap implemented as `POST /auth/firebase/bootstrap`.
- [x] Owner bootstrap creates/links the global SupportOps user only; it creates no tenant membership, platform access, or support-agent profile.
- [x] Organization/workspace signup contract implemented as authenticated `POST /workspaces`.
- [x] Transactional tenant + administrator membership creation flow implemented.
- [x] Derived tenant-scoped onboarding state/checklist implemented as `GET /onboarding`.
- [x] Deterministic default `general_support` queue bootstrap implemented.
- [~] Tenant-configurable policy/SLA templates remain future dynamic policy/SLA work; Phase 1C does not invent a policy engine.
- [~] Full database-backed owner-signup/workspace-onboarding acceptance remains pending manual user rerun because PostgreSQL was unreachable in the Codex environment.

### 8. Customer identity cleanup

- [x] Customer portal claim exchange implemented.
- [x] Separate customer bearer-token flow implemented with `auth_scope=customer_portal`.
- [x] Auto-created support-intake customer users no longer receive hidden/random hashed passwords.
- [x] Explicit user identity/provider semantics implemented:
  - `identity_kind`;
  - `auth_provider`;
  - `password_login_enabled`.
- [x] Support-intake-created customer identities are portal-only, password-login-disabled, and not tenant staff identities.
- [x] Same global identity can later receive staff membership, but customer portal tokens still cannot authorize tenant staff APIs.
- [ ] Browser/session hardening remains future production-hardening work.

### 9. Phase 1D acceptance preparation

- [x] Migration added: `e2f3a4b5c6d7_phase_1d_customer_identity_provider.py`.
- [x] OpenAPI snapshots regenerated.
- [x] Frontend generated API types regenerated.
- [x] Focused identity regression test file added: `tests/integration/test_customer_identity.py`.
- [x] Short static checks passed for touched Phase 1D backend files.
- [~] Focused database-backed identity test was attempted but did not run because PostgreSQL was unreachable from Codex.
- [ ] User-run focused database-backed Phase 1D acceptance pending.
- [ ] User-run full Phase 1 backend/frontend acceptance pending.

---

# Customer Messaging Status

Implemented:

- [x] Customer ownership checks.
- [x] Customer-visible/internal visibility separation.
- [x] Realtime event after customer follow-up commit.
- [x] Resolved ticket reopens when customer follows up.
- [x] Waiting-for-customer lifecycle progresses when customer responds.

Gaps:

- [ ] Customer message history is not paginated.
- [x] Staff ticket-list latest-message preview no longer transfers all visible history for page tickets.
- [~] Customer follow-up idempotency is metadata-query based.
- [ ] No DB uniqueness invariant was found for concurrent duplicate customer follow-up protection.
- [~] Customer portal follow-up and draft-send publish `message.committed`; generic `/messages` creation does not publish it consistently.

---

# Realtime Status

Implemented:

- [x] Redis Pub/Sub SSE foundation.
- [x] Presence heartbeat/TTL.
- [x] Typing TTL.
- [x] Frontend polling/refetch fallback.

Gaps:

- [ ] No durable replay.
- [ ] No Last-Event-ID recovery.
- [ ] Presence TTL expiry does not explicitly emit offline.
- [ ] Typing TTL expiry does not explicitly emit stopped-typing.
- [~] Generic message realtime publication inconsistency remains.

---

# Customer Intake Status

Current target-branch behavior:

- [x] Ticket, conversation, messages, and customer portal claim are committed first.
- [x] Response does not wait for optional AI/routing.
- [x] Response returns portal claim with `workflow_status="queued"`.
- [~] Post-intake AI/assignment runs using `asyncio.create_task(...)`.

Remaining durability gap:

- [ ] Background task is process-local.
- [ ] API/process restart can abandon AI enrichment/assignment.
- [ ] No durable outbox/job/reconciliation path currently guarantees continuation.

This is future domain-event/outbox/background-work debt, not a blocker to immediate portal handoff.

---

# AI / Evidence Status

- [x] `DraftEvidence` exists structurally.
- [!] `TicketResponseDraftService._validation_evidence_for_draft()` still returns an empty `DraftEvidence()`.
- [ ] Evidence-populated draft/action validation remains future Phase 10 work.

---

# Contract Drift

- [x] `backend/openapi.json` regenerated and includes the current workspace/onboarding and staff invitation preview routes.
- [x] `frontend/openapi.json` synced from the regenerated backend contract.
- [x] Both routers are registered in backend code.
- [x] `frontend/src/types/api.generated.ts` regenerated from the synced frontend OpenAPI contract.
- [x] `PROJECT_STATUS.md` synchronized for Phase 1 final polish status.

---

# Critical defect register

## P0

- None newly proven in this documentation-only audit.

## P1

- Phase 1 final backend database-backed acceptance remains pending because PostgreSQL was unreachable from Codex.
- Full Phase 1 backend/frontend acceptance remains pending user-run long gates.
- Customer follow-up idempotency lacks an observed DB uniqueness invariant for concurrent duplicate protection.
- Post-intake AI/assignment continuation is not durable across process restart.

## P2

- Customer message history lacks pagination.
- Customer ticket detail/message history remains unpaginated; keep this for the rich messaging phase unless a smaller compatibility-safe pagination pass is explicitly scheduled.
- Redis Pub/Sub realtime has no durable replay/Last-Event-ID recovery.
- Presence/typing TTL expiry does not emit explicit offline/stopped events.
- `DraftEvidence` is not populated from verified business evidence.
- Browser tokens remain in localStorage pending session hardening.
- Global `User.role` remains visible in identity/customer compatibility contracts and should eventually be replaced with an explicit identity-kind contract.

---

# Revised product phases

1. Account, Workspace, Employee & Tenant Lifecycle.
2. Conversation Orchestrator & Structured Conversation State.
3. Rich Customer Messaging & Interactive Conversation UI.
4. AI/Human Ownership, Seamless Handoff & AI Copilot.
5. First-Class Action Execution.
6. Policy & Approval Decision Engine.
7. Dynamic Routing, Workforce, Skills, Queues & SLA.
8. External Connector / Tool Framework.
9. Domain Events, Transactional Outbox, Automation & Proactive Support.
10. Evidence-Grounded AI Safety & Draft/Action Validation.
11. Realtime Agent/Supervisor Operational Experience.
12. Outcome Analytics, Evaluation, Audit & Optimization.

---

# Current Recommended Next Step

Stay in Phase 1.

Recommended next action:

## Phase 1C Manual Acceptance

Phase 1C workspace-owner signup and onboarding is implemented locally, but database-backed acceptance is not complete until the user reruns the focused backend tests after the onboarding-query defect fix and test-fixture auth assertion fix. Stop here before Phase 2/customer identity cleanup/policy engine work.

Phase 1A acceptance and performance closure evidence:

- Invitation suite: `DEBUG=false pytest -q tests/integration/test_staff_invitations.py` passed, `14 passed`.
- Tenant auth suite: `DEBUG=false pytest -q tests/integration/test_tenant_auth_context.py` passed, `16 passed`.
- Full backend after acceptance fixes: `575 passed, 0 failed, 0 skipped, 0 xfailed, 0 xpassed, 2 warnings` in `985.23s`.
- Final full backend after performance remediation: `575 passed, 0 failed, 0 skipped, 0 xfailed, 0 xpassed, 2 warnings` in `999.87s`.
- Venv used: `/home/mithon-hossain/projects/SupportOps-account/backend/.venv`; it does not resolve to the shared `supportops-ai` venv.

Dashboard/workspace performance audit:

| Page | Role | Primary API requests | Blocking / parallel behavior | Finding |
| --- | --- | --- | --- | --- |
| `/dashboard` | administrator | `/analytics/overview`, `/analytics/tickets`, `/analytics/agent-runs`, `/analytics/approvals`, `/analytics/sla`, `/analytics/queues` | analytics queries run in parallel after auth/tenant context; required loading is overview/tickets/sla | No frontend waterfall remediation applied. |
| `/dashboard` | supervisor | same analytics family | analytics queries run in parallel after auth/tenant context | No frontend waterfall remediation applied. |
| `/dashboard/tickets` | supervisor/support agent/administrator | `/tickets` | one blocking list request after auth/tenant context; `keepPreviousData` already used | Verified backend overfetch in ticket-list message metadata and remediated. |
| `/dashboard/tickets/[ticketId]/workspace` | supervisor/support agent/administrator | `/tickets/{id}/workspace`, `/assignments/agents`, `/assignments/tickets/{id}/preview`, staff events/presence | workspace is the primary blocking request; agents/preview are secondary and role/selection-gated | No redesign; existing workspace message window remains bounded. |
| `/support/tickets` | customer | `/customer/tickets` | one customer ticket-list request with 15s refetch | Customer detail/history pagination remains future debt. |
| `/platform/companies` | platform administrator | `/platform/tenants?page=1&page_size=50` | one platform list request | No remediation applied in this batch. |

Measured remediation:

- Before: old staff ticket-list metadata query transferred all visible messages for page tickets. Temporary rollback-cleaned measurement with `25` tickets and `80` visible messages each transferred `2000` rows in `15.92 ms`.
- After: `TicketQueryService._message_metadata_by_ticket()` now uses a grouped/windowed SQL query returning one metadata row per ticket. Same data returned `25` metadata rows in `8.42 ms`; full new `/tickets` service list measured `90.64 ms` in the same local DB environment.
- Focused verification after remediation: `DEBUG=false pytest -q tests/integration/test_ticket_list.py tests/integration/test_tickets.py::test_customer_cannot_be_ticket_assignee tests/integration/test_tenant_customer_order_ticket_isolation.py tests/integration/test_customer_order_authorization.py` passed, `18 passed, 1 warning`.
- No migration, Redis cache, dashboard redesign, data-limit hiding, or frontend behavior change was introduced.

Focused Phase 1C verification observed in this pass:

- `DEBUG=false alembic heads` reported `d0e1f2a3b4c5 (head)`.
- Backend compile on touched Phase 1C files passed.
- Backend Ruff on touched Phase 1C files passed.
- `npm test -- workspace-onboarding.test.tsx` passed, `1` file / `5` tests.
- `npm test -- login-page.test.tsx` passed, `1` file / `6` tests.
- `npm test -- employees-page.test.tsx` passed, `1` file / `4` tests.
- Targeted frontend ESLint on touched Phase 1C files passed.
- `backend/openapi.json`, `frontend/openapi.json`, and `frontend/src/types/api.generated.ts` were regenerated.

Blocked verification:

- In this Codex environment, `DEBUG=false pytest -q tests/integration/test_workspace_onboarding.py` exited before running tests because the configured PostgreSQL database was unreachable while verifying the T1 schema.

User-supplied database-backed follow-up:

- `DEBUG=false alembic heads` reported `d0e1f2a3b4c5 (head)`.
- `DEBUG=false pytest -q tests/integration/test_tenant_auth_context.py` passed, `16 passed, 1 warning in 8.20s`.
- First `DEBUG=false pytest -q tests/integration/test_workspace_onboarding.py` run failed, `6 failed, 1 warning in 4.80s`, all failing on invalid `SupportAgentProfile.is_active` reference.
- Follow-up patch removed that invalid filter, made workspace creation rollback-safe if onboarding response assembly fails, and made the focused test names/slugs rerun-safe.
- Subsequent user-supplied focused rerun showed `5 passed, 1 failed`; the remaining failed auth assertion was classified as a test fixture defect because the `client` fixture reuses and mutates the same `anonymous_client` object.
- Follow-up patch moved the unauthenticated `/workspaces` assertion onto a truly anonymous client before login and expanded privilege-injection rejection coverage.
- Targeted login remediation removed the duplicate pre-redirect `/auth/me`; authentication still flows through Firebase token, SupportOps user resolution, membership discovery, tenant context, and TenantMembership-derived role/permissions before tenant data renders.
- Targeted Support Team remediation added tenant-scoped `/employees` pagination/search and changed the frontend so the employee table is not blocked by secondary invitation/queue metadata requests.
- Backend compile and Ruff on the touched follow-up files passed locally; database-backed rerun remains pending.

Do not begin Phase 2 Conversation Orchestrator work until Phase 1 final manual database-backed/full acceptance is complete.

---

# Testing guidance

Backend targeted commands for Phase 1C acceptance:

```bash
cd backend
source .venv/bin/activate
DEBUG=false alembic heads
DEBUG=false pytest -q tests/integration/test_workspace_onboarding.py
DEBUG=false pytest -q tests/integration/test_employees.py
```

Frontend targeted commands for Phase 1C acceptance:

```bash
cd frontend
npm test -- workspace-onboarding.test.tsx
npm test -- login-page.test.tsx
npm test -- employees-page.test.tsx
npx eslint src/app/onboarding/workspace/page.tsx src/app/dashboard/page.tsx src/app/dashboard/employees/page.tsx src/app/login/page.tsx src/hooks/use-employees.ts src/lib/api/workspaces.ts src/lib/api/employees.ts src/providers/auth-provider.tsx src/types/domain.ts tests/workspace-onboarding.test.tsx tests/login-page.test.tsx tests/employees-page.test.tsx tests/test-server.ts
```

Do not treat a green unit test suite alone as sufficient for account provisioning. Database migration, Firebase identity flow, tenant isolation, role restrictions, frontend/backend contract generation, and end-to-end invitation acceptance must also be tested.

---

# Update rules for this file

After each meaningful coding batch, update:

1. checkboxes completed;
2. failures/blockers discovered;
3. migrations added;
4. tests added;
5. test results actually run in the current pass;
6. architectural decisions made;
7. remaining tasks;
8. `Current Recommended Next Step`.

This README is intended to function as the day-to-day implementation handoff so that work can be resumed without re-auditing the entire repository each time.
