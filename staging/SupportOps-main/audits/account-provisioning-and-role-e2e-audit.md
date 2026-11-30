# Account Provisioning And Role E2E Audit

Date: 2026-08-01
Repository: `/home/mithon-hossain/projects/supportops-ai`
Branch: `docs/production-handover`
Commit: `06ed33d0a9d67a30961c6e780062456ab69d9143`
Mode: Final P0 remediation verification from a clean remote worktree.

## Executive Summary

Final classification: **Development in progress**.

The confirmed P0 public privileged-account-creation vulnerability is closed. `POST /users` is no longer public, administrators may create any role, supervisors may create only support agents, and customers/support agents cannot create users or self-assign privileged roles. Generic user list/detail/update operations are administrator-only.

The broader product remains **Development in progress** because staff invitation, password reset/change, lockout/throttling, audit history, and frontend employee lifecycle workflows are still open.

Active residual issue count: **12 total**.

Severity breakdown:

| Severity | Count |
| --- | ---: |
| P0 Critical | 0 |
| P1 High | 4 |
| P2 Medium | 6 |
| P3 Low | 2 |

Release blocker count: **9**.

## Verification Evidence

Backend service evidence:

- Compose file defines PostgreSQL and Redis only.
- `docker compose ps` initially failed inside the sandbox because Docker is emulated through Podman and `/run/user/1000/libpod` was read-only.
- Safe Podman environment workaround allowed non-destructive inspection.
- PostgreSQL health: `/var/run/postgresql:5432 - accepting connections`.
- Redis health: `PONG`.
- Backend DB-backed commands hang inside the sandbox network namespace at `engine.connect()`, but pass outside the sandbox.

Backend verification:

- Command: `source /home/mithon-hossain/projects/supportops-ai/backend/.venv/bin/activate && export DEBUG=false && python -m compileall app tests`
- Result: passed.
- Command: `source /home/mithon-hossain/projects/supportops-ai/backend/.venv/bin/activate && export DEBUG=false && ruff check .`
- Result: `All checks passed!`
- Focused command: `pytest -q tests/integration/test_users.py tests/integration/test_internal_notes.py tests/integration/test_auth.py tests/integration/test_authorization.py tests/test_fixture_isolation.py`
- Focused result: `32 passed in 11.99s`.
- Full command: `pytest -q`
- Full result: `373 passed in 326.26s (0:05:26)`.


### Final exact-commit P0 verification

- Verified commit: `06ed33d0a9d67a30961c6e780062456ab69d9143`.
- Verification source: clean detached worktree created from
  `origin/docs/production-handover`.
- `python -m compileall app tests`: passed.
- `ruff check .`: passed.
- Focused message, approval, response-draft, and storage suite:
  `53 passed in 128.43s`.
- Full backend suite: `397 passed in 373.44s`.
- Alembic head: `9f1a2b3c4d5e`.
- `alembic upgrade head`: passed.
- Single Alembic head: confirmed.
- Clean worktree status after verification: confirmed.
- Public privileged account creation: closed.
- Customer access to staff-only messages and internal metadata: closed.
- Cross-ticket response-draft access and text-edit approval bypass: closed.
- Drafts are bound to authoritative approval requests.
- Older, unrelated, pending, rejected, cancelled, or mismatched approvals
  cannot clear the current approval state.

Frontend verification:

- `npm run api:types`: passed; `openapi.json -> src/types/api.generated.ts [315.3ms]`.
- `npm run lint`: passed with `0 errors, 19 warnings`.
- `npm run typecheck`: passed; Next route types generated successfully.
- Focused unit command: `npm run test -- tests/auth-provider.test.tsx tests/role-navigation.test.tsx tests/role-isolation.test.tsx tests/ticket-detail-page.test.tsx tests/workspace-page.test.tsx tests/approvals-page.test.tsx tests/approval-detail-page.test.tsx`
- Focused unit result: `7 passed` test files, `36 passed` tests, duration `5.88s`.
- Focused Playwright command first failed in sandbox with `Timed out waiting 120000ms from config.webServer`.
- Focused Playwright command rerun outside sandbox passed.
- Focused Playwright result: `12 passed (1.4m)`.

Previous unauthenticated user-creation exploit evidence:

| Requested Role | HTTP Status | Returned Role | Cleanup |
| --- | ---: | --- | --- |
| customer | 201 | customer | deleted exact temporary audit user |
| support_agent | 201 | support_agent | deleted exact temporary audit user |
| supervisor | 201 | supervisor | deleted exact temporary audit user |
| administrator | 201 | administrator | deleted exact temporary audit user |

Current adversarial test evidence:

- Anonymous callers cannot create any role through `/users`.
- Customers cannot create support-agent, supervisor, or administrator users.
- Support agents cannot create support-agent, supervisor, or administrator users.
- Supervisors can create support agents but cannot create supervisors or administrators.
- Administrators can create all roles.
- Anonymous/customer/support-agent/supervisor callers cannot access generic user detail.
- Non-admin callers cannot change roles or deactivate users.
- Inactive users cannot log in; existing tokens are rejected after deactivation.
- Existing tokens reflect role changes because `/auth/me` reloads the user from the database.

## Direct Answers To The 18 Audit Questions

1. Can an administrator create or invite a supervisor account? **Partially Implemented.** Administrators can create supervisors through protected `/users`; invitation is still missing.
2. Is that workflow available through the actual product UI? **Missing.** Employees page has a disabled `+ Invite employee` button.
3. Is the backend endpoint securely protected? **Yes for the confirmed P0.** `POST /users` now requires auth and role checks.
4. Can a supervisor create or invite a support-agent login account? **Partially Implemented.** Supervisors can create support-agent users through protected `/users`; invitation is still missing.
5. Is supervisor-to-agent provisioning available in the UI? **Missing for account provisioning.** Existing agent profiles can be viewed/configured elsewhere, but account creation/invite is not functional.
6. Can a supervisor create an agent profile? **Implemented in backend.** `POST /assignments/agents` requires supervisor/admin.
7. Can a supervisor add agents to queues? **Implemented.** Queue membership create/delete endpoints require supervisor/admin; queue specialty UI exists.
8. Can the new support agent activate and log in? **Partially Implemented.** Login works if a password is supplied at protected creation; no activation or one-time setup flow exists.
9. Can the assigned agent see assigned tickets? **Implemented.** Backend ticket query and E2E coverage support assigned-ticket visibility.
10. Can the assigned agent respond to the customer? **Implemented.** Message and workspace flows are covered by backend and Playwright evidence.
11. Can supervisors approve sensitive actions? **Implemented.** Approval decision endpoints require supervisor/admin and focused tests passed.
12. Is the complete hierarchy E2E product workflow complete? **No.** P0 is closed, but invitation and lifecycle UX remain missing.
13. Which parts are only APIs? **User creation, agent-profile creation, assignment mutations, approval decisions, draft/internal note flows.** Some have UI; user provisioning does not.
14. Which parts are only seeded or test setup? **Initial test admin bootstrap now uses direct service helpers; production admin bootstrap is an explicit non-HTTP script.**
15. What is missing? **Invitation, setup token, password reset/change, frontend lifecycle UI, account audit history, lockout, offboarding.**
16. What is insecure? **The confirmed public privileged creation and public user lookup are remediated. Residual risks include placeholder secret defaults, localStorage bearer tokens, missing login throttling, attachment production controls, and missing audit logs.**
17. What currently fails? **No backend verification gate failed after remediation.**
18. Is this production-ready? **No.** Classification is **Development in progress**.

## User-Creation Endpoint Audit

| Method | Path | Auth | Allowed Callers | Assignable Roles | Public Role Choice | Admin Supplies Password | Invitation Token | Activation | Audit Event | Frontend Consumer | Tests |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| POST | `/users` | Bearer token | Administrator: all roles; Supervisor: support_agent only | policy-scoped `UserRole` values | No | Yes, password is in request body | No | `is_active` defaults true | No | No real provisioning UI | adversarial tests in `test_users.py` |
| GET | `/users` | Bearer token | Administrator only | N/A | N/A | N/A | N/A | N/A | No | No verified production UI | `test_users.py` |
| GET | `/users/{user_id}` | Bearer token | Administrator only | N/A | N/A | N/A | N/A | N/A | No | No verified production UI | `test_users.py` |
| PATCH | `/users/{user_id}` | Bearer token | Administrator only | all roles via protected update | No | N/A | No | `is_active` can be changed | No | No verified production UI | `test_users.py` |

Primary evidence:

- `backend/app/api/v1/users.py` protects `POST /users`, `GET /users`, `GET /users/{user_id}`, and `PATCH /users/{user_id}`.
- `backend/app/schemas/user.py:7` includes `role: UserRole`.
- `backend/app/services/user.py` applies create/update persistence and policy helper.
- `backend/scripts/bootstrap_admin.py` provides explicit non-HTTP administrator bootstrap.

## Staff Account Lifecycle

| Capability | Status | Source Evidence | API Contract | Frontend UI | Tests | Production Blocker |
| --- | --- | --- | --- | --- | --- | --- |
| Administrator bootstrap | Partially Implemented | explicit script exists | non-HTTP script | No UI | Compile/full tests | No for P0; broader ops gap remains |
| Staff invitation | Missing | Employees invite button disabled | None | Disabled | None | Yes |
| Invitation acceptance | Missing | No invite token contract found | None | None | None | Yes |
| One-time password setup | Missing | `UserCreate.password` required | None | None | None | Yes |
| Password reset | Missing | No reset route found | None | None | None | Yes |
| Password change | Missing | No change route found | None | None | None | Yes |
| Account activation | Partially Implemented | protected user update | Admin-only PATCH | None | Focused tests | Yes, because no full workflow |
| Account deactivation | Partially Implemented | protected user update and auth rejection | Admin-only PATCH | None | Focused tests | Yes, because no full workflow |
| Account lockout | Missing | No lockout state found | None | None | None | Yes |
| Login throttling | Missing | Auth login has no throttle | None | None | None | Yes |
| Expired invitations | Missing | No invitation model | None | None | None | Yes |
| Invitation revocation | Missing | No invitation model | None | None | None | Yes |
| Role promotion | Partially Implemented | protected user update | Admin-only PATCH | None | Focused tests | Yes, because no full workflow |
| Role demotion | Partially Implemented | protected user update | Admin-only PATCH | None | Focused tests | Yes, because no full workflow |
| Forced logout after role change | Partially Implemented | `/auth/me` reloads DB role | Admin-only PATCH | Frontend cache clears on identity change | Focused tests | Yes, because no token revocation list |
| Forced logout after deactivation | Partially Implemented | `get_current_user()` rejects inactive users | Admin-only PATCH | None | Focused tests | Yes, because no full offboarding workflow |
| Audit history | Missing | No account audit model found | None | None | None | Yes |
| Employee offboarding | Missing | No offboarding route | None | None | None | Yes |

## Complete Ticket Workflow Assessment

| Step | Backend | Frontend | Automated Test | Current Result | E2E Confidence |
| --- | --- | --- | --- | --- | --- |
| Customer submits support request | Implemented | Implemented | Yes | Focused E2E passed | High |
| Customer/ticket/conversation/message created | Implemented | Implemented | Yes | Backend focused passed | High |
| Supervisor sees ticket | Implemented | Implemented | Yes | Focused E2E passed | High |
| Supervisor previews assignment | Implemented | Implemented | Yes | Focused E2E passed | High |
| Supervisor assigns ticket | Implemented | Implemented | Yes | Focused E2E passed | High |
| Assigned support agent sees ticket | Implemented | Implemented | Yes | Focused E2E passed | High |
| Other support agent cannot update/reply | Implemented | Partially Implemented | Yes | Backend focused passed | Medium |
| Assigned agent opens workspace | Implemented | Implemented | Yes | Focused E2E passed | High |
| Assigned agent reads customer message | Implemented | Implemented | Yes | Focused E2E passed | High |
| Assigned agent creates internal note | Implemented | Implemented | Yes | Focused E2E passed | High |
| Assigned agent receives AI suggestions | Implemented | Implemented | Yes | Focused E2E passed | Medium |
| AI suggestion inserts safe customer text only | Implemented | Implemented | Yes | Focused E2E passed | Medium |
| Agent edits and sends reply | Implemented | Implemented | Yes | Focused E2E passed | High |
| Customer sees reply | Implemented | Implemented | Yes | Focused E2E passed | High |
| Customer sends follow-up | Implemented | Implemented | Yes | Focused E2E passed | High |
| Agent receives follow-up | Implemented | Implemented | Yes | Focused E2E passed | High |
| Sensitive recommendation creates approval | Implemented | Implemented | Yes | Backend focused passed | Medium |
| Support agent cannot approve | Implemented | Implemented | Yes | Focused unit passed | High |
| Supervisor inspects/decides approval | Implemented | Implemented | Yes | Focused unit passed | High |
| Agent resolves ticket | Implemented | Implemented | Yes | Focused E2E passed | Medium |
| Customer follow-up reopens resolved ticket | Implemented | Implemented | Yes | Focused E2E passed | High |
| Closed-ticket behavior enforced | Implemented | Implemented | Yes | Focused E2E passed | High |
| Customer cannot access another customer ticket | Implemented | Implemented | Yes | Focused E2E passed | High |

## Role Navigation And Network Activity

| Role | Landing Route | Sidebar / UI Scope | Backend Scope | Verification |
| --- | --- | --- | --- | --- |
| administrator | `/dashboard` | Full internal dashboard including evaluations/knowledge | Administrator plus supervisor/staff endpoints | Focused unit and E2E passed |
| supervisor | `/dashboard` | Dashboard, analytics, approvals, employees, queues, tickets | Supervisor plus staff endpoints | Focused unit and E2E passed |
| support_agent | `/dashboard/tickets` | Ticket inbox/workspace only | Staff endpoints with assigned-ticket limits | Focused unit and E2E passed; no supervisor assignment requests in support-agent tests |
| customer | customer portal routes | `/support` and ticket claim/ticket pages | Owned customer portal endpoints only | Focused E2E passed |

Frontend session behavior:

- Token identity changes trigger query cancellation/removal.
- Same-tab custom event is wired.
- Browser `storage` event is wired.
- Customer role is redirected away from internal dashboard.
- Logout clears token and React Query cache.

Residual concern:

- Session tokens are stored in browser storage and the repository recommends a hardened production session design.

## Approval Functionality

Approval support exists for refund, cancellation, return/replacement, payment issue, and escalation review contracts. Listing/filtering/detail/approve/reject APIs exist. Support-agent decision controls are hidden and backend approval decisions require `SupervisorUser`.

Current focused verification:

- Approval page/detail tests were included in the focused unit gate.
- Result: all focused unit tests passed, `36 passed`.

## Assignment Functionality

Implemented:

- Queue creation and update.
- Agent profile creation and update.
- Queue membership create/delete.
- Assignment preview.
- Automatic assignment.
- Manual assignment.
- Reassignment.
- Unassignment.
- Workload reads.
- Assignment history.
- Restricted support-agent profile/workload reads.

Current focused verification:

- Backend assignment tests included in the `61 passed` focused backend gate.
- Supervisor assignment Playwright scenario passed in the focused E2E gate.

## Production Security Findings Summary

See `audits/production-blocker-register.md` for full details.

Top blockers:

- P0 public privileged account creation is closed.
- P1 public user lookup is closed.
- P1 missing secure staff provisioning lifecycle.
- P1 missing password reset/change/lockout/login throttling.
- P1 missing account/audit logs for privileged operations.
- P1 production deployment/security operations not defined.

## Operational Readiness

| Area | Status |
| --- | --- |
| PostgreSQL deployment | Local Compose only |
| Redis deployment | Local Compose only |
| Backend deployment | Missing production target |
| Frontend deployment | Missing production target |
| Ollama deployment | Documented dependency, no production service target |
| Reverse proxy | Missing |
| TLS | Missing |
| Secrets manager | Missing |
| Persistent attachment storage | Local filesystem only |
| Structured logs | Partial |
| Error monitoring | Missing |
| Uptime monitoring | Missing |
| Metrics | Application analytics exist; ops metrics missing |
| Alerting | Missing |
| Automated migrations | Missing |
| Backup | Documentation only |
| Restore drills | Missing verified evidence |

## Files Inspected

Inspected at minimum:

- `README.md`
- `PROJECT_STATUS.md`
- `backend/README.md`
- `frontend/README.md`
- `docker-compose.yml`
- `backend/.env.example`
- `backend/app/main.py`
- `backend/app/api/router.py`
- `backend/app/api/v1/users.py`
- `backend/app/api/v1/auth.py`
- `backend/app/api/v1/assignments.py`
- `backend/app/api/v1/tickets.py`
- `backend/app/api/v1/customer_portal.py`
- `backend/app/api/v1/messages.py`
- `backend/app/api/v1/approvals.py`
- `backend/app/api/v1/ai.py`
- `backend/app/api/v1/storage.py`
- `backend/app/core/authorization.py`
- `backend/app/core/dependencies.py`
- `backend/app/core/security.py`
- `backend/app/models/user.py`
- `backend/app/models/support_agent.py`
- `backend/app/models/agent_queue_membership.py`
- `backend/app/models/support_queue.py`
- `backend/app/models/ticket.py`
- `backend/app/schemas/user.py`
- `backend/app/schemas/auth.py`
- `backend/app/schemas/assignment.py`
- `backend/app/services/user.py`
- `backend/app/services/assignment.py`
- `backend/tests/`
- `frontend/src/app/login/`
- `frontend/src/app/dashboard/employees/`
- `frontend/src/app/dashboard/queues/`
- `frontend/src/app/dashboard/tickets/`
- `frontend/src/app/dashboard/approvals/`
- `frontend/src/providers/auth-provider.tsx`
- `frontend/src/lib/api/`
- `frontend/src/hooks/`
- `frontend/src/components/`
- `frontend/tests/`
- `frontend/e2e/`
- `frontend/tests/e2e/`
- `frontend/openapi.json`
- `frontend/src/types/api.generated.ts`
- `frontend/package.json`
- `docs/`
- `audits/`
