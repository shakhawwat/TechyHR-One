# SupportOps AI Operations Console

Purpose: onboard frontend engineers to the Next.js customer portal and staff dashboard.

Audience: frontend engineers.

Related documents: [../docs/README.md](../docs/README.md), [../docs/services/frontend-service.md](../docs/services/frontend-service.md), [../docs/handover/frontend-engineer.md](../docs/handover/frontend-engineer.md), [../docs/api/README.md](../docs/api/README.md).

## Structure

| Path | Purpose |
| --- | --- |
| `src/app/` | Next.js App Router pages for login, support portal, customer tickets, dashboard, and forbidden page. |
| `src/providers/` | App-level providers including React Query and staff `AuthProvider`. |
| `src/lib/api/` | Central API client, token stores, and API error type. |
| `src/hooks/` | Shared React Query hooks for analytics, queues, agents, and realtime ticket events. |
| `src/components/chat/` | Shared customer/staff chat primitives. |
| `src/components/workspace/` | Ticket workspace composer, internal notes, image loading, lifecycle controls. |
| `src/types/` | Generated OpenAPI types and domain aliases. |
| `tests/` | Vitest/MSW tests. |
| `e2e/` | Playwright E2E flow. |

## Routes

Public and customer routes:

- `/support`
- `/support/claim`
- `/support/tickets`
- `/support/tickets/[ticketId]`

Internal routes:

- `/login`
- `/dashboard`
- `/dashboard/tickets`
- `/dashboard/tickets/[ticketId]`
- `/dashboard/tickets/[ticketId]/workspace`
- `/dashboard/approvals`
- `/dashboard/agent-runs`
- `/dashboard/employees`
- `/dashboard/queues`
- `/dashboard/workforce`
- `/dashboard/sla`
- `/dashboard/safety`
- `/dashboard/memory`
- `/dashboard/evaluations`
- `/forbidden`

## Authentication and Session Storage

Staff login uses `loginRequest()` against `/auth/login`, then calls `/auth/me` to confirm role before routing. Staff tokens are stored in localStorage key `supportops.staff.session`; customer portal tokens use `supportops.customer.session`. `AuthProvider` keeps staff token state, clears authenticated React Query cache on identity changes, listens for `supportops:staff-session-changed`, and synchronizes cross-tab changes with the browser `storage` event.

Role landing:

- `support_agent` -> `/dashboard/tickets`
- `supervisor` -> `/dashboard`
- `administrator` -> `/dashboard`
- `customer` -> customers use `/support` and related customer-portal routes; customer accounts are not permitted to use internal `/dashboard` routes, and the internal dashboard auth guard redirects customer-role access to `/forbidden`.

## API Client

Use `apiRequest()` from `src/lib/api/client.ts` for JSON requests. It attaches staff bearer tokens unless `auth: false` or `authToken` is provided. Customer functions pass `customerTokenStore.get()` explicitly. Uploads use `uploadFile()` and the unprefixed backend route `/storage/upload`.

Do not append `/api/v1` to `NEXT_PUBLIC_API_BASE_URL`; backend routes are mounted at root.

## React Query and Role Gating

Unauthorized hooks must not mount just to receive a `403`. Pages that require supervisor or administrator privileges should gate queries using confirmed `useAuth()` role and an `enabled` flag.

## Chat, Attachments, and AI Suggestions

The shared chat components render customer and staff messages from canonical message payloads. Attachments are uploaded through the central API client and downloaded through authenticated image helpers. Staff workspace AI suggestions render customer-safe `customer_reply` text; inserting a suggestion copies only that text into the composer and does not send automatically.

## Local Development

```bash
cd /home/mithon-hossain/projects/supportops-ai/frontend
npm ci
printf 'NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000\n' > .env.local
npm run dev
```

## API Types

`openapi.json` is a backend-derived snapshot. Refresh only after an intentional backend contract change:

```bash
cd /home/mithon-hossain/projects/supportops-ai/frontend
curl --fail --silent --show-error http://127.0.0.1:8000/openapi.json -o openapi.json
npm run api:types
git diff -- openapi.json src/types/api.generated.ts
```

The backend must be running before the `curl` command. Commit both `openapi.json` and `src/types/api.generated.ts` when the reviewed backend contract intentionally changed.

## Quality Commands

```bash
npm run api:types
npm run lint
npm run typecheck
npm run test
npm run build
npm run test:e2e
```

Do not run typecheck and build concurrently.
