# Current Product Audit — R0 Source Reconciliation

- Date: 2026-08-23 00:06:45 +0600
- Repository: `/home/mithon-hossain/projects/SupportOps-account`
- Branch: `feature/account-workspace-provisioning`
- Commit: `7880dd4968f74c801aa8b9fa2ec64223f300e59c`
- Product identity: **SupportOps by Supgent**
- Scope: current-source audit and historical finding reconciliation only.
- Explicit non-scope: Phase 2 implementation, commits, pushes, destructive cleanup, production redesign, and business-logic changes.

## 1. Executive status

R1 MULTI-TENANT FOUNDATION: **ACCEPTED**.

OVERALL PRODUCT PHASE 1: **NOT YET ACCEPTED**.

The current source is much healthier than the old audit trail suggests: tenant-role authority, owner workspace provisioning, staff invitations, customer portal identity separation, employee pagination, frontend lint/typecheck, production build, and the R1 multi-tenant foundation all have accepted evidence. Remaining open findings are P2/P3/deferred hardening items, not open P1 blockers.

R2: **NOT STARTED**.

PRODUCT PHASE 2: **NOT STARTED**.

The four R1 P1 findings below are now resolved by accepted source, migration,
backend, frontend, and E2E evidence. The product is not production-ready:
P2, P3, deferred production-hardening, and later Phase 1 acceptance work remain.

## 2. Working tree and hygiene

Observed status before audit changes:

```text
## feature/account-workspace-provisioning...origin/feature/account-workspace-provisioning
 M backend/.env.example
?? backend/..env.swp
```

Pre-existing working-tree items preserved:

- `backend/.env.example` changes `STAFF_INVITATION_URL_BASE` from `http://localhost:3000/invite/accept` to `http://localhost:3000`.
- `backend/..env.swp` is an untracked editor swap/hygiene artifact. It was not removed.

Ignored local files inspected as environment hygiene:

- `backend/.env`
- `frontend/.env.local`
- generated caches such as `__pycache__`, `.next`, `.pytest_cache`, `.ruff_cache`, and `node_modules` are covered by `.gitignore`.

## 3. Static verification

Backend:

```text
cd backend
source .venv/bin/activate
which python
/home/mithon-hossain/projects/SupportOps-account/backend/.venv/bin/python
which pytest
/home/mithon-hossain/projects/SupportOps-account/backend/.venv/bin/pytest
python -c "import sys; print(sys.executable)"
/home/mithon-hossain/projects/SupportOps-account/backend/.venv/bin/python
export DEBUG=false
python -m compileall app tests
passed
ruff check .
All checks passed!
```

Migration script head:

```text
cd backend
source .venv/bin/activate
DEBUG=false alembic heads
e2f3a4b5c6d7 (head)
```

`DEBUG=false alembic current` was stopped after it waited longer than this short R0 audit should permit; current database revision was not verified in this pass.

Frontend:

```text
cd frontend
npm run lint
passed
npm run typecheck
passed
npm run build
passed
```

Workspace:

```text
git diff --check
passed
```

No full backend pytest, full frontend test suite, Playwright suite, persistent server, migration run, or production deployment was started.

## 4. Current issue counts after R1 acceptance

| Severity | Count |
| --- | ---: |
| P0 open | 0 |
| P1 open | 0 |
| P1 acceptance pending | 0 |
| P2 | 5 |
| P3 | 2 |
| Deferred production hardening | 5 |

## 4.1 R1 acceptance evidence

Backend:

```text
python -m compileall app tests -q
PASS

ruff check .
PASS

pytest -q tests
609 passed, 2 warnings in 1268.62s (0:21:08)

Focused backend reconciliation
49 passed, 2 warnings in 52.89s

alembic heads
f3a4b5c6d7e8 (head)

alembic current
f3a4b5c6d7e8 (head)
```

PostgreSQL was reachable / accepting connections. R1 backend production
regressions found during final reconciliation: `0`.

Final backend reconciliation classified:

- `14` backend failures as `STALE_TEST_AUTH_SETUP`;
- `1` backend failure as `STALE_TEST_EXPECTATION`;
- `0` real backend regressions.

Frontend:

```text
Final Scenario A
1 passed (21.4s)

Final focused Playwright
10 passed (44.9s)

Final complete Playwright
14 passed (46.5s)

npm run api:types
PASS

npm run lint
PASS

npm run typecheck
PASS

npm run test
32 files passed
194 tests passed
Duration 19.74s

npm run build
PASS

git diff --check
PASS
```

Final frontend E2E reconciliation:

- agent-runs stale tenant/auth E2E fixture corrected;
- customer-agent Scenario A stale fixture/UI expectations corrected;
- Playwright backend launcher made repository-relative;
- no production behavior was weakened to make tests pass;
- no production files were changed by final Scenario A closure.

## 5. Current findings and remediation order

### SUP-P1-001 — Public support intake is not workspace/tenant addressable

- Severity: P1
- Category: `RESOLVED`
- Affected files:
  - `backend/app/api/v1/support.py`
  - `backend/app/services/support_request.py`
  - `backend/app/services/customer.py`
  - `backend/app/api/v1/orders.py`
- Pre-R1 evidence:
  - Public support endpoints are mounted at `/support/...` with no workspace slug, tenant header, or signed tenant handoff.
  - `SupportRequestService.submit_request()` resolves submitted order numbers through `order_repository.get_by_number()` and customer records through global repository helpers.
  - `CustomerService.create_customer()` defaults to `LEGACY_TENANT_ID` when no tenant is provided.
  - `GET /orders/verify/public` explicitly verifies against `LEGACY_TENANT_ID`.
- Failure scenario: two Supgent customer companies using SupportOps cannot safely run public support intake with the same order/customer identifier space because the public request path does not identify which tenant owns the interaction.
- R1 remediation:
  - added workspace-slug addressed public support routes that resolve an active `Tenant` by `Tenant.slug` server-side before order, customer, and ticket creation;
  - kept legacy `/support/...` routes explicitly bound to `LEGACY_TENANT_ID`;
  - tenant-scoped support request idempotency, customer, order, and ticket lookups are used by the new workspace routes.
- Acceptance status: RESOLVED by R1 acceptance.

### SUP-P1-002 — Customer/order identifier uniqueness is still global where the product is tenant-local

- Severity: P1
- Category: `RESOLVED`
- Affected files:
  - `backend/app/models/customer.py`
  - `backend/app/models/order.py`
  - `backend/alembic/versions/6097faa714ed_create_customers_table.py`
  - `backend/alembic/versions/8ca04b0cd3ea_create_orders_and_order_items_tables.py`
  - `backend/alembic/versions/d9a7aa586504_add_tracking_number_to_orders.py`
- Pre-R1 evidence:
  - `Customer.user_id` and `Customer.external_customer_id` are unique globally.
  - `Order.order_number` and `Order.tracking_number` are unique globally.
  - Current repositories and services included tenant-scoped lookup methods, but database constraints still enforced global uniqueness for several tenant-local identifiers.
- Failure scenario: Tenant A and Tenant B cannot both have external customer `CUST-100`, order `1001`, or tracking number reused by different merchant systems, even when their tenant IDs differ.
- R1 remediation:
  - converted customer/order ORM constraints to tenant-local uniqueness for `(tenant_id, user_id)`, `(tenant_id, external_customer_id)`, `(tenant_id, order_number)`, and `(tenant_id, tracking_number)`;
  - preserved global `User` identity while allowing multiple tenant-local `Customer` identities for the same user;
  - added an Alembic migration that first detects conflicting duplicate tenant-local data and raises instead of merging or deleting rows.
- Acceptance status: RESOLVED by R1 acceptance.

### SUP-P1-003 — Checked-in OpenAPI snapshots are stale relative to the live FastAPI app

- Severity: P1
- Category: `RESOLVED`
- Affected files:
  - `backend/openapi.json`
  - `frontend/openapi.json`
  - `frontend/src/types/api.generated.ts`
  - `backend/app/api/v1/auth.py`
- Pre-R1 evidence:
  - Checked-in `backend/openapi.json` and `frontend/openapi.json` each contain 171 paths and do not include `/auth/firebase/bootstrap`.
  - The live FastAPI app schema exposes 172 paths and includes `POST /auth/firebase/bootstrap`.
  - `frontend/src/app/signup/page.tsx` calls `/auth/firebase/bootstrap`.
- Failure scenario: generated frontend API types and external contract consumers can miss the owner bootstrap endpoint even though the runtime route exists.
- R1 remediation:
  - regenerated `backend/openapi.json`;
  - synchronized `frontend/openapi.json`;
  - regenerated `frontend/src/types/api.generated.ts`;
  - added a deterministic OpenAPI drift guard comparing the live FastAPI app schema, backend snapshot, and frontend snapshot.
- Acceptance status: RESOLVED by R1 acceptance.

### SUP-P1-004 — Customer/staff storage authorization and tenant propagation mismatch

- Severity: P1
- Category: `RESOLVED`
- Affected files:
  - `frontend/src/lib/api/client.ts`
  - `frontend/src/components/workspace/authenticated-image.tsx`
  - `backend/app/api/v1/storage.py`
  - `backend/app/core/tenant_context.py`
  - `backend/app/core/dependencies.py`
  - `backend/app/services/storage.py`
  - `backend/app/services/message.py`
  - `backend/app/api/v1/customer_portal.py`
  - `backend/app/core/authorization.py`
- Pre-R1 evidence:
  - Customer upload uses `customerTokenStore.get()` when `uploadFile(..., "customer")` is called, but direct upload does not send `X-Tenant-ID`.
  - Customer download in `AuthenticatedImageAttachment` uses `customerTokenStore.get()` when `authScope="customer"`, but direct download does not send `X-Tenant-ID`.
  - Staff upload/download use `tokenStore.get()`, but these direct storage fetches also do not send `X-Tenant-ID`.
  - `/storage/upload` and `/storage/download/{storage_key}` both require `TenantAuthContext`.
  - `TenantAuthContext` rejects `request.state.auth_scope == "customer_portal"` before storage can check customer identity, ticket ownership, conversation ownership, tenant ownership, or message visibility.
  - A staff user with multiple active tenant memberships can receive `409 Active tenant selection required` on direct storage upload/download because the selected tenant is not propagated on these requests.
  - For staff downloads, after tenant resolution the storage endpoint checks only `ticket.tenant_id == auth_context.tenant.id`; it does not enforce ticket visibility or role/assignment rules, and the code comment says staff can view all attachments in this MVP.
  - `MessageService.validate_attachment_storage_scope()` prevents a message from attaching a `tenants/{other_tenant}/...` storage key, but this does not fix direct storage endpoint authorization.
- Failure scenario: customer portal attachment upload/download can fail with 403 because customer portal tokens cannot authorize `TenantAuthContext`; multi-workspace staff attachment upload/download can fail with 409 because the direct storage calls omit the active tenant header; staff in the selected tenant can read any message attachment in that tenant even if normal ticket visibility/assignment rules would not allow it.
- R1 remediation:
  - customer portal claim exchange now embeds tenant/customer/ticket/conversation claims into the customer portal access token;
  - storage upload/download accepts customer portal scope through customer/ticket/conversation/tenant/message-visibility checks instead of weakening staff `TenantAuthContext`;
  - staff storage remains tenant-context gated and now propagates `X-Tenant-ID` from the selected workspace in direct frontend storage calls;
  - staff storage checks selected tenant and role/assignment visibility before serving attachments;
  - upload requests now include the ticket id needed to bind a storage key to the authorized ticket tenant.
- Acceptance status: RESOLVED by R1 acceptance.

### SUP-P2-001 — Product identity and customer-facing terminology remain inconsistent

- Severity: P2
- Category: `OPEN_CONFIRMED`
- Affected files:
  - `frontend/src/app/layout.tsx`
  - `frontend/src/app/login/page.tsx`
  - `frontend/src/app/invite/accept/page.tsx`
  - `frontend/src/app/onboarding/workspace/page.tsx`
  - `frontend/src/app/support/page.tsx`
  - `frontend/src/components/chat/message-bubble.tsx`
  - `backend/app/core/config.py`
  - root audit/status docs
- Evidence:
  - Source still uses `SupportOps AI` in customer-facing labels and metadata.
  - Several owner/invite flows expose implementation details such as Firebase, PostgreSQL, and tenant provisioning.
- Failure scenario: the product presents as multiple brands or as an implementation prototype rather than **SupportOps by Supgent**.
- Remediation phase: R2 brand/UX cleanup after R1 foundations.

### SUP-P2-002 — Password/account lifecycle UI is incomplete

- Severity: P2
- Category: `OPEN_NEEDS_RUNTIME_VERIFICATION`
- Affected files:
  - `frontend/src/app/login/page.tsx`
  - `frontend/src/app/signup/page.tsx`
  - `frontend/src/lib/firebase/session.ts`
- Evidence:
  - Firebase login/signup and email verification exist.
  - A clear customer/admin-facing forgot-password, password-reset, or password-change flow was not found in current frontend source.
- Failure scenario: a staff user who forgets a password cannot self-recover from the SupportOps UI without operator/manual Firebase intervention.
- Remediation phase: R2.

### SUP-P2-003 — Multi-workspace selection exists, but persistent workspace identity/switching needs product verification

- Severity: P2
- Category: `OPEN_NEEDS_RUNTIME_VERIFICATION`
- Affected files:
  - `frontend/src/providers/auth-provider.tsx`
  - `frontend/src/components/layout/role-aware-sidebar.tsx`
  - `frontend/src/app/dashboard/**`
- Evidence:
  - Multiple memberships render a `Choose your active workspace` gate.
  - Active tenant ID is persisted through `tenantContextStore`.
  - No source-confirmed persistent workspace switcher or always-visible active workspace affordance was verified in the shell.
- Failure scenario: users with multiple workspaces can choose a workspace at login but may not have a clear, safe way to see or switch active workspace while working.
- Remediation phase: R1/R2 depending UX acceptance priority.

### SUP-P2-004 — Live runtime/E2E coverage is still narrower than the product journey

- Severity: P2
- Category: `OPEN_CONFIRMED`
- Affected files:
  - `backend/tests/integration/**`
  - `frontend/tests/**`
  - `frontend/tests/e2e/**`
- Evidence:
  - Backend full suite was reported green by the user, and current static checks pass.
  - Existing frontend tests cover many unit/component flows, but live browser coverage for full owner signup, workspace creation, live invitation email, multi-workspace switching, public support intake, attachment/storage, and customer claim handoff remains incomplete.
- Failure scenario: static/component acceptance passes while cross-service browser behavior, provider configuration, or tenant-routing regressions remain unseen.
- Remediation phase: R1/R2 acceptance hardening.

### SUP-P2-005 — Staff lifecycle mutations lack immutable employee/invitation audit events

- Severity: P2
- Category: `OPEN_CONFIRMED`
- Affected files:
  - `backend/app/api/v1/employees.py`
  - `backend/app/services/employee.py`
  - `backend/app/api/v1/staff_invitations.py`
  - `backend/app/services/staff_invitation.py`
  - `backend/app/models/tenant.py`
  - `backend/app/models/staff_invitation.py`
  - `backend/alembic/versions/**`
- Evidence:
  - Employee role/deactivation changes mutate `TenantMembership.role` and `TenantMembership.is_active` directly through `EmployeeService.update_employee()`.
  - Staff invitation create/revoke/resend/exchange mutates `StaffInvitation` and `TenantMembership` rows directly.
  - Current source has ticket lifecycle, ticket assignment, notification, trace, and memory event tables, but no dedicated immutable audit-event table/model for tenant employee role changes, deactivation/reactivation, invitation revoke/resend, or invitation acceptance.
- Failure scenario: administrators can change employee authority or invitation lifecycle state without a durable append-only audit trail suitable for later compliance/security review.
- Remediation phase: R2 governance/compliance hardening, or R1 if required before acceptance.

### SUP-P3-001 — Historical documentation is stale and conflicts with current source

- Severity: P3
- Category: `STALE_DOCUMENTATION`
- Affected files:
  - `PROJECT_STATUS.md`
  - `README.md`
  - `FRONTEND_REDESIGN_AUDIT.md`
  - `FRONTEND_REDESIGN_PLAN.md`
  - `FRONTEND_REDESIGN_PROGRESS.md`
  - `FRONTEND_ROLE_ROUTE_MATRIX.md`
  - `FRONTEND_TERMINOLOGY_MAP.md`
  - `FRONTEND_UX_ISSUE_REGISTER.md`
  - `SUPPORTOPS_FRONTEND_REDESIGN_DECISION.md`
  - `SUPPORTOPS_ROLE_IA_MAP.md`
  - `audits/**`
- Evidence:
  - Several historical docs describe issues that are now partially or fully resolved by current source.
  - Product identity is inconsistent across docs.
- Failure scenario: future phases chase stale findings or overstate acceptance based on old snapshots.
- Remediation phase: R3 documentation consolidation.

### SUP-P3-002 — Local untracked swap file remains in the backend directory

- Severity: P3
- Category: `OPEN_CONFIRMED`
- Affected files:
  - `backend/..env.swp`
- Evidence:
  - `git status` reports `?? backend/..env.swp`.
- Failure scenario: local environment noise causes confusion during status reviews or accidental disclosure if manually added.
- Remediation phase: local hygiene; do not remove in this audit without explicit permission.

### SUP-PROD-001 — Browser token persistence needs production hardening

- Severity: Deferred production hardening
- Category: `DEFERRED_PRODUCTION_HARDENING`
- Affected files:
  - `frontend/src/lib/api/auth.ts`
  - `frontend/src/lib/api/client.ts`
  - `frontend/src/providers/auth-provider.tsx`
- Evidence:
  - Staff and customer tokens are stored in browser storage abstractions backed by `localStorage`.
- Failure scenario: token exposure risk is higher than a hardened cookie/session architecture.
- Remediation phase: production hardening.

### SUP-PROD-002 — Live email delivery remains environment-dependent

- Severity: Deferred production hardening
- Category: `DEFERRED_PRODUCTION_HARDENING`
- Affected files:
  - `backend/app/services/staff_invitation_delivery.py`
  - `backend/app/core/config.py`
  - `backend/.env.example`
- Evidence:
  - Resend is optional and falls back to copy-link behavior.
  - Real provider delivery, DNS, SPF/DKIM/DMARC, and bounce handling are not proven by current source/static checks.
- Failure scenario: invitation acceptance works in copy-link mode but production email delivery fails operationally.
- Remediation phase: production hardening.

## 6. Resolved historical issues in current source

The following historical findings are considered `RESOLVED_IN_CURRENT_SOURCE` or no longer supported as current blockers:

- Tenant authority now centers on active `TenantMembership.role` through `backend/app/core/tenant_context.py` rather than global `User.role` for staff tenant operations.
- Staff invitation create/list/revoke/resend/preview/exchange flows exist and are tenant scoped.
- Supervisor invitation authority is narrower than Administrator authority.
- Owner signup exists at `/signup` and uses Firebase verification plus backend bootstrap.
- Workspace onboarding exists at `/onboarding/workspace` and `POST /workspaces` provisions tenant, creator Administrator membership, and baseline queue.
- Employee list endpoint is paginated/searchable and the stale first-page pagination test failure was addressed in prior work.
- Customer portal tokens are separated from staff tenant handoff.
- Support Agent empty dashboard state is no longer treated as a permission failure.
- Frontend TypeScript timer error in `frontend/src/app/invite/accept/page.tsx` is resolved in the current committed source.
- R0.1 correction: historical attachment/storage authorization concerns are **not** resolved; they are now tracked as `SUP-P1-004`.

## 7. Historical findings still requiring runtime verification

These are not open P1 source defects after R1 acceptance, but still need
later browser/database/provider passes before overall Product Phase 1
acceptance:

- Real company-owner signup in browser with Firebase email verification.
- Real workspace creation after owner signup.
- Real staff invitation email through Resend, not copy-link fallback.
- Staff invite acceptance with wrong-account handling and final role landing path.
- Multi-workspace account selection and switching behavior.

## 7.1 R0.1 canonical correction findings

Pre-R1 storage flow verdict:

- Customer upload token: `frontend/src/lib/api/client.ts` uses `customerTokenStore.get()` when `uploadFile(file, "customer")` is called.
- Customer download token: `frontend/src/components/workspace/authenticated-image.tsx` uses `customerTokenStore.get()` when `authScope="customer"`.
- Customer storage tenant header: direct `/storage/upload` and `/storage/download/{storage_key}` calls do not send `X-Tenant-ID`.
- Staff upload/download token: direct storage calls use `tokenStore.get()`.
- Staff storage tenant header: direct storage calls do not send `X-Tenant-ID`.
- Backend dependency: both storage endpoints use `TenantAuthContext`.
- Customer portal scope: `TenantAuthContext` rejects `customer_portal` auth scope in `backend/app/core/tenant_context.py`.
- Customer attachment authorization: the intended download branch checks customer identity, customer profile in selected tenant, ticket ownership, and message visibility, but customer portal tokens cannot reach that branch because `TenantAuthContext` rejects them first.
- Staff attachment authorization: storage download checks selected tenant only; it does not call the normal ticket visibility or support-agent assignment checks.
- Multi-workspace staff behavior: source-proven risk of 409 on direct storage upload/download because selected tenant is absent from direct storage requests.
- Customer portal behavior: source-proven risk of 403 on direct storage upload/download because customer portal scope is rejected by the storage dependency.

Other pre-R1 omission checks:

- Public intake: R0.1 source-proved that public order verification and support intake routed through global/legacy tenant behavior, including `LEGACY_TENANT_ID` defaults. Severity was P1 rather than P0 because it required multi-tenant public intake usage and did not, by itself, prove an unauthenticated cross-tenant read/write exploit for already tenant-addressed staff APIs. R1 resolved this P1 issue.
- Global uniqueness: R0.1 source-proved that `Customer.user_id`, `Customer.external_customer_id`, `Order.order_number`, and `Order.tracking_number` were SQLAlchemy column-level global unique constraints/indexes, not composite tenant-local uniqueness constraints. R1 resolved this P1 issue.
- Workspace switcher: a multi-membership `Choose your active workspace` gate exists in `frontend/src/providers/auth-provider.tsx`, and tenant selection is stored in `tenantContextStore`; no persistent switcher was found in the sidebar, top nav, app shell, or a dedicated workspace selector component.
- Audit history: tenant employee role/deactivation and staff invitation lifecycle changes do not appear to write dedicated immutable employee/invitation audit events. This is now tracked as `SUP-P2-005`.
- Forgot password: no `sendPasswordResetEmail`, `confirmPasswordReset`, `updatePassword`, or equivalent Firebase password reset flow was found in frontend source, so `SUP-P2-002` remains open.
- Branding: canonical product identity remains company **Supgent**, product **SupportOps**, preferred presentation **SupportOps by Supgent**.

## 8. API contract drift

R0 API contract drift was confirmed:

- Live app schema: 172 paths, includes `POST /auth/firebase/bootstrap`.
- Checked-in `backend/openapi.json`: 171 paths, missing `/auth/firebase/bootstrap`.
- Checked-in `frontend/openapi.json`: 171 paths, missing `/auth/firebase/bootstrap`.
- `frontend/src/app/signup/page.tsx` calls the missing generated-contract route.

R1 resolved this by regenerating backend OpenAPI, syncing frontend OpenAPI,
regenerating `frontend/src/types/api.generated.ts`, and adding a deterministic
OpenAPI drift guard. `SUP-P1-003` is resolved.

## 9. Migration state

Alembic script topology has a single accepted R1 head:

```text
f3a4b5c6d7e8 (head)
```

Database current revision:

```text
f3a4b5c6d7e8 (head)
```

Important tenant/account revisions present:

- `b1c2d3e4f6a7_add_tenant_foundation.py`
- `f6a7b8c9d0e1_add_user_firebase_uid.py`
- `a7b8c9d0e1f2_add_platform_access.py`
- `b8c9d0e1f2a3_add_staff_invitations.py`
- `c9d0e1f2a3b4_make_staff_invitation_timestamps_timezone_aware.py`
- `d0e1f2a3b4c5_staff_lifecycle_phase_1b.py`
- `e2f3a4b5c6d7_phase_1d_customer_identity_provider.py`
- `f3a4b5c6d7e8_r1_tenant_local_customer_order_uniqueness.py`

## 10. Test coverage gaps

Current source has broad backend integration coverage, frontend component tests,
and accepted R1 E2E coverage, including tenant authority, onboarding, staff
invitations, customer identity, public support workspace routing, storage, and
frontend auth/provider tests. Remaining gaps:

- immutable staff lifecycle audit-event tests for employee role/deactivation and invitation lifecycle mutations;
- multi-workspace switcher/active workspace UX tests after product decision;
- browser-level owner signup and invitation acceptance with real Firebase/Resend configuration;
- production storage provider behavior and malware/content validation;
- account recovery/password reset journey tests.

## 11. Historical audit reconciliation

Historical audit findings should be interpreted through current source, not treated as automatically current:

- `FRONTEND_REDESIGN_*` and `FRONTEND_*_MAP` documents remain useful for UX intent but contain stale implementation assumptions.
- `SUPPORTOPS_ROLE_IA_MAP.md` remains useful for target role information architecture but should not override current tenant-authority source.
- Existing `audits/**` remain a valuable trail but should be superseded for current blockers by this R0 audit.

## 12. Recommended remediation order

1. R1 — Multi-tenant foundation: **ACCEPTED**.
2. R2 — Verify or add active workspace display/switching UX.
3. R2 — Add immutable staff lifecycle audit events.
4. R2 — Complete password/account recovery UX.
5. R2 — Normalize product identity to **SupportOps by Supgent** and remove customer-facing implementation jargon.
6. R2/R3 — Expand browser/provider acceptance coverage.
7. Production hardening — token/session architecture, live email operations, rate limiting, observability, secrets, storage scanning, backups, and provider runbooks.

## 13. Production defects remaining

No P0 outage and no open P1 R1 blocker remain after accepted R1 evidence.
Production-relevant P2/P3/deferred findings remain:

- product identity and customer-facing terminology remain inconsistent;
- password/account lifecycle UI is incomplete;
- persistent workspace identity/switching needs product verification;
- live runtime/E2E coverage remains narrower than the full product journey;
- staff lifecycle mutations lack immutable employee/invitation audit events;
- historical documentation and local hygiene issues remain;
- production hardening items remain deferred.

Overall Product Phase 1 is not yet accepted until later R2/R3/R4/R5
acceptance work closes or consciously scopes the remaining findings. Product
Phase 2 has not started.
