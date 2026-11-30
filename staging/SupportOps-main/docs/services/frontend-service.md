# Frontend Service

Purpose: describe the Next.js service.

Audience: frontend and DevOps engineers.

Related documents: [../../frontend/README.md](../../frontend/README.md), [../operations/testing.md](../operations/testing.md).

Run locally:

```bash
cd /home/mithon-hossain/projects/supportops-ai/frontend
npm ci
printf 'NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000\n' > .env.local
npm run dev
```

Build:

```bash
npm run build
npm run start
```

`NEXT_PUBLIC_API_BASE_URL` must be the unprefixed backend origin. The frontend uses App Router, React Query, localStorage bearer tokens, shared chat components, and generated OpenAPI types.
