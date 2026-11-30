# Authorization Boundaries

Purpose: document security boundaries between roles.

Audience: frontend, backend, DevOps, and security reviewers.

Related documents: [../architecture/authentication-and-rbac.md](../architecture/authentication-and-rbac.md), [../api/README.md](../api/README.md).

Backend authorization is authoritative. Frontend route hiding and disabled links are user-experience safeguards only.

## Platform vs Tenant Authorization

The SupportOps control plane is separate from customer-company tenant
administration.

- `platform_admin` comes from explicit active `PlatformAccess` in PostgreSQL.
- Tenant administrator authority comes from
  `TenantMembership.role=administrator`.
- Firebase authenticates identity only and does not grant platform authority.
- A tenant administrator without active `PlatformAccess` must receive `403`
  from `/api/v1/platform/*`.
- Platform APIs do not use `X-Tenant-ID` to grant authority.

| Role | Allowed scope | Prohibited examples |
| --- | --- | --- |
| `customer` | Own customer portal tickets, messages, feedback, authorized storage downloads | Internal dashboard, staff tickets, analytics, assignments, approvals |
| `support_agent` | Staff ticket inbox, assigned-ticket workspace actions, staff realtime for accessible tickets | Supervisor analytics, workforce/queue management mutations, administrator evaluations/users/knowledge mutations |
| `supervisor` | Staff plus assignment management, approvals, analytics, simulations, supervisor lifecycle actions | Administrator-only user/order/customer/knowledge creation when dependency requires administrator |
| `administrator` | Administrator dependencies and inherited staff/supervisor surfaces | Customer-only claim-token flow as staff session |
| `platform_admin` | Read-only `/platform` control-plane tenant metadata and aggregate operational counts | Tenant impersonation, tenant ticket mutation, raw customer conversations, attachment metadata/content, credentials, billing/provisioning mutations in CP1 |

Relevant backend files:

- `backend/app/core/dependencies.py`
- `backend/app/core/authorization.py`
- `backend/app/core/platform_auth.py`
- `backend/app/services/ticket_query.py`
- `backend/app/api/v1/*`

Role switching: `AuthProvider` clears authenticated query cache and re-routes by confirmed `/auth/me`. Same-tab and cross-tab staff session changes are synchronized.
