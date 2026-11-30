# Authentication And RBAC

Purpose: document implemented identity and authorization behavior.

Audience: frontend, backend, DevOps, and security reviewers.

Related documents: [../security/authorization-boundaries.md](../security/authorization-boundaries.md), [../api/authentication.md](../api/authentication.md).

## Backend

`POST /auth/login` validates credentials and returns a JWT bearer token. `GET /auth/me` restores the authenticated user. `get_current_user()` in `app/core/dependencies.py` decodes the JWT and loads the user. `app/core/authorization.py` defines `AuthenticatedUser`, `StaffUser`, `SupervisorUser`, and `AdministratorUser`.

Firebase authentication, when used, is identity-only. SupportOps PostgreSQL
remains authoritative for tenant membership, tenant-local role, and platform
access.

The internal SupportOps platform console uses a separate global authorization
record:

```text
authenticated User
  -> PlatformAccess
  -> active?
  -> role == platform_admin
```

This does not include `tenant_id`. It is intentionally separate from
`TenantMembership`, so a customer-company administrator is not a platform
administrator by default.

## Frontend

Staff token key: `supportops.staff.session`.

Customer token key: `supportops.customer.session`.

After login, the frontend stores the token, calls `/auth/me`, and routes by confirmed role. Staff session replacement emits `supportops:staff-session-changed` in the same tab and listens for browser `storage` events across tabs. `AuthProvider` cancels/removes protected React Query cache when the token/user/role changes.

## Role Matrix

| Role | Landing route | Visible frontend scope | Backend scope |
| --- | --- | --- | --- |
| `customer` | Customer portal after claim exchange | `/support`, `/support/claim`, `/support/tickets` | Customer portal endpoints for owned tickets and storage access. Customer users are not permitted to use internal `/dashboard` routes; current internal dashboard guard redirects customer-role access to `/forbidden`. |
| `support_agent` | `/dashboard/tickets` | Ticket inbox/workspace and assigned-ticket operations | Staff endpoints; ticket updates/messages are scoped by assignment checks. |
| `supervisor` | `/dashboard` | Dashboard, analytics, approvals, assignment management, queues, workforce | Supervisor endpoints plus staff endpoints. |
| `administrator` | `/dashboard` | Supervisor surfaces plus administrator-only evaluations, users, customers, orders, knowledge admin | Administrator endpoints plus supervisor/staff endpoints. |
| `platform_admin` | `/platform` | Read-only SupportOps platform console for tenant metadata/aggregates | `/api/v1/platform/*` through explicit `PlatformAccess`; does not derive from tenant role. |

Frontend hiding is usability, not security. Backend authorization remains authoritative.
