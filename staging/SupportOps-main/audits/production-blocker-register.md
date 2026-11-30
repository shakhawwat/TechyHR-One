# Production Blocker Register

Date: 2026-08-01
Repository: `/home/mithon-hossain/projects/supportops-ai`
Branch: `docs/production-handover`
Commit: `06ed33d0a9d67a30961c6e780062456ab69d9143`
Status: Updated after final clean-worktree P0 verification.

Active residual issue count: **12 total**.

| ID | Severity | Title | Status | Release Blocker | Owner |
| --- | --- | --- | --- | --- | --- |
| AP-001 | P0 Critical | Public privileged account creation | Remediated | No | Backend |
| AP-002 | P1 High | Public user lookup by UUID | Remediated | No | Backend |
| AP-003 | P1 High | No secure staff invitation or one-time setup lifecycle | Open | Yes | Backend / Product |
| AP-004 | P1 High | No password reset/change, lockout, or login throttling | Open | Yes | Backend / Security |
| AP-005 | P1 High | No account or privileged-operation audit history | Open | Yes | Backend / Security |
| AP-006 | P1 High | Production deployment/security operations are not defined | Open | Yes | DevOps |
| AP-007 | P2 Medium | Employees UI advertises account lifecycle but actions are disabled | Open | Yes | Frontend / Product |
| AP-008 | P2 Medium | User lifecycle APIs are backend-only and not full onboarding workflows | Open | Yes | Backend / Frontend |
| AP-009 | P2 Medium | Browser localStorage bearer-token design needs production hardening | Open | Yes | Frontend / Security |
| AP-010 | P2 Medium | Attachment storage/security controls are local-development grade | Open | Yes | Backend / DevOps |
| AP-011 | P2 Medium | Placeholder/default secret handling requires production guardrails | Open | Yes | DevOps / Security |
| AP-012 | P2 Medium | Sandbox/local runtime mismatch can block verification | Open | No | DevOps |
| AP-013 | P3 Low | Frontend lint warnings remain | Open | No | Frontend |
| AP-014 | P3 Low | Playwright emits repeated `NO_COLOR`/`FORCE_COLOR` warnings | Open | No | Frontend / Tooling |

## Remediated Findings

### AP-001: Public privileged account creation

Severity: P0 Critical

Previous exploit evidence:

- Before remediation, `POST /users` had no authenticated dependency.
- Runtime probe returned `201` for unauthenticated creation of `customer`, `support_agent`, `supervisor`, and `administrator`.

Fix:

- `POST /users` now requires an authenticated caller.
- Administrators may create any user role.
- Supervisors may create only support-agent users.
- Customers and support agents cannot create users.
- Public administrator creation moved out of HTTP into explicit `backend/scripts/bootstrap_admin.py`.
- Test fixtures now bootstrap admin users directly through the service layer instead of relying on public `/users`.

Test evidence:

- Focused: `32 passed in 11.99s`.
- Full backend: `373 passed in 326.26s`.

Release blocker: no, for this specific P0.

### AP-002: Public user lookup by UUID

Severity: P1 High

Previous exploit evidence:

- Before remediation, `GET /users/{user_id}` had no authenticated dependency.

Fix:

- `GET /users`, `GET /users/{user_id}`, and `PATCH /users/{user_id}` now require administrator authorization.
- Integration tests verify anonymous, customer, support-agent, and supervisor callers cannot access generic user detail.

Test evidence:

- Focused: `32 passed in 11.99s`.
- Full backend: `373 passed in 326.26s`.

Release blocker: no, for this specific issue.


## Final P0 Verification Evidence

- Exact commit: `06ed33d0a9d67a30961c6e780062456ab69d9143`.
- Clean remote worktree verification: passed.
- Compile and Ruff: passed.
- Focused security suite: `53 passed in 128.43s`.
- Full backend suite: `397 passed in 373.44s`.
- Alembic head and current revision: `9f1a2b3c4d5e`.
- Single migration head: confirmed.
- Public privileged user creation: closed.
- Staff-only customer message disclosure: closed.
- Response-draft authorization and approval bypass: closed.
- Authoritative approval binding and approval-state transition protection:
  verified.

## Open Findings

### AP-003: No secure staff invitation or one-time setup lifecycle

Severity: P1 High

Evidence:

- No staff invitation model or route found.
- Employees page disabled invite button states the backend mutation contract is missing.
- `UserCreate.password` still requires password at creation time.

Failure scenario:

Administrators or supervisors can create accounts only by supplying an initial password. That closes the public-role-escalation bug but is not a complete production onboarding flow.

Recommended correction:

- Add invitation records, expiry, revocation, one-time setup token, acceptance endpoint, email delivery boundary, and audit events.

Release blocker: yes.

### AP-004: No password reset/change, lockout, or login throttling

Severity: P1 High

Evidence:

- No password reset/change routes found.
- `POST /auth/login` performs credential validation but no throttling or lockout was observed.

Recommended correction:

- Add password change, password reset with one-time tokens, login throttling, lockout/backoff, and monitoring.

Release blocker: yes.

### AP-005: No account or privileged-operation audit history

Severity: P1 High

Evidence:

- No account lifecycle audit model/route found.
- User creation/update writes no immutable audit event.

Recommended correction:

- Add immutable audit events for user creation, invite, acceptance, role changes, activation, deactivation, password reset, assignment overrides, and approval decisions.

Release blocker: yes.

### AP-006: Production deployment/security operations are not defined

Severity: P1 High

Evidence:

- `docs/operations/deployment.md` says implemented infrastructure is local Compose for PostgreSQL and Redis only.

Recommended correction:

- Define production deployment targets, TLS/reverse proxy, secrets manager, CI/CD, automated migrations, backups, monitoring, and incident response runbooks.

Release blocker: yes.

### AP-007: Employees UI advertises account lifecycle but actions are disabled

Severity: P2 Medium

Evidence:

- Employees page describes create/invite/activate behavior but invite/manage controls remain disabled.

Recommended correction:

- Either implement secure invite/manage flows or adjust UI copy to avoid claiming unavailable capabilities.

Release blocker: yes.

### AP-008: User lifecycle APIs are backend-only and not full onboarding workflows

Severity: P2 Medium

Evidence:

- Protected backend user update can now activate/deactivate and change roles.
- There is still no frontend lifecycle workflow, invitation acceptance, offboarding UX, or password reset flow.

Recommended correction:

- Build complete lifecycle UX/API around the secured backend primitives.

Release blocker: yes.

### AP-009: Browser localStorage bearer-token design needs production hardening

Severity: P2 Medium

Evidence:

- Frontend stores staff token under `supportops.staff.session`.

Recommended correction:

- Design production session storage with hardened cookies or equivalent controls, refresh/revocation, CSRF strategy, and token rotation.

Release blocker: yes.

### AP-010: Attachment storage/security controls are local-development grade

Severity: P2 Medium

Evidence:

- Attachment security documentation records missing malware scanning, signed URLs, retention policy, object storage, and quarantine workflow.

Recommended correction:

- Add object storage, signed URL or authenticated streaming design, MIME/content validation, size limits, malware scanning, retention, and quarantine workflows.

Release blocker: yes.

### AP-011: Placeholder/default secret handling requires production guardrails

Severity: P2 Medium

Evidence:

- `.env.example` and local `.env` use `JWT_SECRET_KEY=replace_with_a_secure_random_secret`.

Recommended correction:

- Fail startup in production-like environments when placeholder secrets are present and integrate secret-manager loading.

Release blocker: yes.

### AP-012: Sandbox/local runtime mismatch can block verification

Severity: P2 Medium

Evidence:

- Docker CLI is emulated by Podman locally.
- Some DB-backed checks require execution outside the sandbox network namespace.

Recommended correction:

- Document the Podman environment workaround and add preflight host-connectivity checks.

Release blocker: no.

### AP-013: Frontend lint warnings remain

Severity: P3 Low

Evidence:

- Last frontend audit run passed lint with `0 errors, 19 warnings`.

Release blocker: no.

### AP-014: Playwright emits repeated `NO_COLOR`/`FORCE_COLOR` warnings

Severity: P3 Low

Evidence:

- Last focused Playwright run passed but emitted repeated Node color-variable warnings.

Release blocker: no.

