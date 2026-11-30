# Frontend Engineer Handover

Purpose: practical first-day guide for frontend engineers.

Audience: frontend engineers.

Related documents: [../../frontend/README.md](../../frontend/README.md), [../api/README.md](../api/README.md), [../architecture/authentication-and-rbac.md](../architecture/authentication-and-rbac.md).

## First Day Setup

```bash
cd /home/mithon-hossain/projects/supportops-ai/frontend
npm ci
printf 'NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000\n' > .env.local
npm run dev
```

## Route Map

Customer routes live under `src/app/support`. Staff routes live under `src/app/dashboard`. Shared shell components live in `src/components/shell`, `src/components/layout`, and `src/components/ui`.

## API Usage

Use `apiRequest()`:

```ts
const data = await apiRequest<TicketListResponse>("/tickets", {
  query: { page: 1, page_size: 25 },
});
```

Role-gated query example:

```ts
const enabled = user?.role === "supervisor" || user?.role === "administrator";
useQuery({ queryKey: ["analytics", "memory"], queryFn, enabled });
```

Do not mount unauthorized hooks just to receive `403`.

## Chat And Attachments

Shared chat components are in `src/components/chat`. Uploads use `uploadFile(file, "staff" | "customer")`. AI suggestion insertion copies only customer-safe text to the composer and does not send automatically.

## API Types

```bash
npm run api:types
```

Run after intentional `frontend/openapi.json` refresh.

## Tests

```bash
npm run lint
npm run typecheck
npm run test
npm run build
npm run test:e2e
```

Common mistakes: stale `/api/v1` in API base URL, missing role `enabled` guards, using staff token for customer calls, and manually constructing upload URLs outside `uploadFile()`.
