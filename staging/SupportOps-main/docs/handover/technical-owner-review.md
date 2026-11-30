# Technical Owner Review

Purpose: record the final technical accuracy review for the handover documentation candidate.

Audience: technical owners and reviewers.

Related documents: [../README.md](../README.md), [../../PROJECT_STATUS.md](../../PROJECT_STATUS.md), [../api/api-contract-audit.md](../api/api-contract-audit.md).

Review date: 2026-08-01

Documentation branch/commit: current working tree; no commit hash asserted by this review.

Status: owner sign-off is pending. This review does not mark the application or operational handover as production-ready.

## Files Reviewed

- `README.md`
- `backend/README.md`
- `frontend/README.md`
- `docs/**/*.md`
- Source evidence from `backend/app`, `frontend/src`, `docker-compose.yml`, `backend/.env.example`, `frontend/package.json`, `frontend/openapi.json`, and `backend/openapi.json`

## Role And RBAC Claim Review

| Claim | Documentation location | Frontend evidence | Backend evidence | Result | Correction |
| --- | --- | --- | --- | --- | --- |
| Customers use customer portal routes, not the internal dashboard. | `README.md`, `frontend/README.md`, `docs/architecture/authentication-and-rbac.md` | `frontend/src/app/support`, `frontend/src/providers/auth-provider.tsx` redirects customer-role internal dashboard access to `/forbidden`. | `Customer Portal` routes require authenticated customer ownership; `StaffUser` excludes customers. | Corrected | Replaced misleading generic `customer -> /forbidden` landing language with portal-route boundary language. |
| Support agents land on the ticket inbox. | `frontend/README.md`, `docs/architecture/authentication-and-rbac.md` | `roleLandingPath()` returns `/dashboard/tickets`; sidebar support-agent links stay under `/dashboard/tickets`. | `StaffUser` includes support agents; `TicketQueryService` scopes support-agent ticket reads. | Confirmed | None. |
| Supervisors and administrators land on `/dashboard`. | `frontend/README.md` | `roleLandingPath()` returns `/dashboard` for both roles. | `SupervisorUser` includes supervisor/admin. | Confirmed | None. |
| Frontend hiding is not a security boundary. | Security and RBAC docs | Role-aware sidebar hides/disables links and query `enabled` guards. | `require_roles()` and explicit service checks enforce backend boundaries. | Confirmed | None. |
| Support agents must not call supervisor analytics. | API and frontend docs | `OverviewPage` redirects support agents before analytics hooks mount; analytics pages gate by role. | `analytics.py` requires `SupervisorUser`. | Confirmed focused; live role-switch gate open | Docs preserve live-gate caveat. |
| Assignment mutations require supervisor/admin. | API assignment docs | Supervisor/admin pages expose assignment operations; support-agent workspace avoids agent directory. | `assignments.py` uses `SupervisorUser` for create/update/assign/reassign/unassign. | Confirmed | None. |
| Approval decisions require supervisor/admin; approval reads are staff. | API approval docs | Approval pages are supervisor/admin gated in current UI. | `/approvals` uses `StaffUser`; `/ai/approvals/{id}/approve|reject` use `SupervisorUser`. | Confirmed | None. |
| Analytics require supervisor/admin. | API analytics docs | Analytics hooks are enabled only for supervisor/admin pages. | `analytics.py` uses `SupervisorUser`. | Confirmed | None. |
| Evaluations are stricter in frontend than backend. | `docs/api/evaluations.md` | Frontend evaluation pages use administrator role checks. | Agent-run evaluation endpoints allow staff; dataset/execution endpoints use `SupervisorUser`. | Corrected | Added explicit frontend/backend difference. |
| Attachments require authenticated access. | API/storage/security docs | Upload/download helpers attach bearer tokens. | `storage.py` uses `AuthenticatedUser`; customer download checks ownership and customer-visible message visibility. | Confirmed | Clarified staff attachment access is broad in this MVP. |
| AI processing requires supervisor/admin, while staff can read AI run/review data. | AI docs | Workspace reads suggestions from workspace endpoint; approval/detail pages read AI data. | `/ai/tickets/{id}/process` uses `SupervisorUser`; run/review reads use `StaffUser`. | Confirmed | None. |

## Endpoint Comparison

Backend OpenAPI was regenerated from `app.main:app` using `backend/.venv` with `DEBUG=false`.

| Check | Result |
| --- | --- |
| Current backend OpenAPI paths | 148 |
| Current backend OpenAPI operations | 164 |
| `backend/openapi.json` compared with generated schema | Matches |
| `frontend/openapi.json` compared with generated schema | Matches |
| Backend routes missing from documentation | None at endpoint-group level; exact schemas delegated to OpenAPI. |
| Documented routes missing from backend | None found in reviewed docs. |
| Frontend calls without backend routes | None found by source/OpenAPI comparison in this review. |
| Stale OpenAPI operations | None found. |
| Undocumented authorization differences | Evaluation frontend/admin gate is stricter than backend supervisor/staff split; documented. |

## Environment Variable Comparison

`docs/operations/environment-variables.md` documents variables found through Pydantic settings, `os.environ`, `process.env`, Docker Compose, tests, and Playwright configuration.

| Check | Result |
| --- | --- |
| Documented variables | 65 |
| Undocumented variables found | None in this review. |
| Documented but unused variables | `API_V1_PREFIX` is read by settings but not used for router mounting; documented as present but routes mount at root. |
| Secret handling | Real local `.env` values were not read or published. |

## Authentication And Session Description Comparison

| Item | Evidence | Result |
| --- | --- | --- |
| Staff localStorage key | `frontend/src/lib/api/auth.ts` | `supportops.staff.session` confirmed. |
| Customer localStorage key | `frontend/src/lib/api/auth.ts` | `supportops.customer.session` confirmed. |
| Same-tab event name | `STAFF_SESSION_CHANGED_EVENT` | `supportops:staff-session-changed` confirmed. |
| Cross-tab behavior | `AuthProvider` storage listener | `supportops.staff.session` and legacy `supportops.session` changes sync session state. |
| Login replacement sequence | `frontend/src/app/login/page.tsx` | Login stores token, calls `/auth/me`, then routes by confirmed role. |
| Query-cache cleanup | `AuthProvider` | Authenticated queries are cancelled/removed on token replacement; logout clears query client. |
| Live role-switching | `PROJECT_STATUS.md` | Not verified complete; docs preserve open gate. |

## AI Documentation Comparison

| Claim | Evidence | Result |
| --- | --- | --- |
| `LLM_DRAFT_ENABLED=false` uses deterministic fallback | `SupportDraftingService.generate()` | Confirmed. |
| Provider is Ollama when enabled | `OllamaLLMProvider`, `get_llm_provider()` | Confirmed. |
| Ollama endpoint | `OllamaLLMProvider` uses configured base URL for provider calls. | Confirmed at service level. |
| Known facts and missing information are included in prompt construction | `backend/app/services/llm.py` | Confirmed. |
| Validator rejects internal phrases, unsupported actions, redundant questions, and selected unsafe claims | `backend/app/services/draft_validation.py` | Confirmed. |
| Fallback reason is recorded | `DraftResult.fallback_reason`, workspace suggestion schema | Confirmed. |
| Ranked suggestion fields include evidence, confidence, approval flag, provider, fallback reason, attachment notice | `backend/app/schemas/workspace.py` | Confirmed. |
| AI image analysis is prohibited | Current docs/security statement; no image-content analysis path verified | Confirmed as boundary statement. |
| Complete raw-model scenario acceptance | `PROJECT_STATUS.md` | Remains open; not claimed complete. |

## DevOps Implementation Comparison

| Claim | Evidence | Result |
| --- | --- | --- |
| Compose services are PostgreSQL and Redis only | `docker-compose.yml` | Confirmed. |
| Backend container is implemented in Compose | `docker-compose.yml` | Not implemented; docs state not defined. |
| Frontend container is implemented in Compose | `docker-compose.yml` | Not implemented; docs state not defined. |
| Ollama container is implemented in Compose | `docker-compose.yml` | Not implemented; docs state not defined. |
| TLS, reverse proxy, CI/CD, Kubernetes, Terraform, cloud deployment, monitoring, log aggregation, secret manager, automated backups, zero-downtime deployment | Repository inspection | Recommended, not currently implemented. |

## Validation Results

| Check | Result |
| --- | --- |
| Broken links | 0 broken links in 49 Markdown files after this review. |
| Mermaid diagrams | 6 diagrams checked; no diagram implies implemented infrastructure beyond frontend, backend, PostgreSQL, Redis, local storage, and optional Ollama. |
| Secret scan | No bearer/JWT/private-key/API-key/database-password matches in handover docs. Repository-wide scan also found historical seeded-demo credentials and demo emails in `audits/` and `scripts/`; those require owner review but were not introduced by this documentation review. |
| Markdown whitespace | `git diff --check` passed. |
| Runtime files changed during this documentation review | None. |

## Unsupported Claims Removed Or Corrected

- Replaced generic customer `/forbidden` landing claims with verified customer portal boundary wording.
- Replaced `npm install` setup commands with `npm ci` where `package-lock.json` exists.
- Clarified evaluation frontend/backend authorization mismatch.
- Strengthened OpenAPI refresh instructions with backend-running requirement, `curl --fail`, diff review, and committing both snapshot and generated types.

## Remaining Owner-Review Items

- Named technical owners must review the documentation candidate.
- Live role-switching and multi-tab verification remain open.
- Full backend suite, full frontend suite, build, and E2E remain open after the latest role-isolation changes.
- Production session hardening remains recommended, not currently implemented.
- Object storage, centralized observability, secret manager integration, backup automation, and deployment pipeline remain recommended, not currently implemented.
- Historical audit and screenshot scripts contain seeded-demo user emails and test password text; owner should decide whether to redact before public handover.

## Sign-Off Fields

Frontend owner: Pending

Backend owner: Pending

DevOps owner: Pending

AI/ML owner: Pending

Security owner: Pending

Product owner: Pending
