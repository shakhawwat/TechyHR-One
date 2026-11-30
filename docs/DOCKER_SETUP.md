# TechyHR One local Docker operation

The stack uses the stable Compose project `techyhr-one-dev`, a private internal network,
and the existing external volumes `docker_techyhr_postgres_data` and
`docker_techyhr_keycloak_data`. PostgreSQL, Keycloak, and the API bind only to loopback.

## Recovery gate

`docker-up.sh` deliberately refuses to replace the legacy `docker-postgres-1` or
`docker-keycloak-1` containers. After reviewing the verified backups and approving the
takeover, remove only those two stopped/approved legacy containers (never their volumes),
then start the new stack. The PostgreSQL init script is Compose-relative and is ignored
for the already-initialized database.

Before first start, copy `infrastructure/docker/.env.docker.example` to
`infrastructure/docker/.env.docker` and enter the existing PostgreSQL credentials. Do
not rotate them. The existing private API and Keycloak `.env` files are preserved.

## Commands

```sh
./scripts/docker-up.sh
./scripts/docker-down.sh
./scripts/docker-status.sh
./scripts/docker-logs.sh api
./scripts/docker-verify.sh
./scripts/docker-migrate.sh          # preflight only
./scripts/docker-migrate.sh --apply  # only after a new backup and review
./scripts/docker-test.sh
docker compose --env-file infrastructure/docker/.env.docker \
  -f infrastructure/docker/compose.dev.yml restart api
```

Shutdown never passes `--volumes`; no reset command exists.

## Ports and identity

- PostgreSQL: `127.0.0.1:55432` through a narrowly scoped TCP proxy to
  `postgres:5432`; PostgreSQL itself remains attached only to the internal network.
- API: `127.0.0.1:8090` to `api:8090`
- Keycloak: `127.0.0.1:8180` to `keycloak:8080`

The browser-visible issuer remains
`http://127.0.0.1:8180/realms/techyhr-dev`. The API uses an explicit internal
backchannel only to retrieve discovery/JWKS; it still requires the exact external
issuer, RS256 signature, audience, authorized party, expiry, and provisioned identity.

For interactive administrator verification, run the existing browser PKCE verifier in
the API image with host networking after the stack is healthy. This prints no token:

```sh
docker run --rm --network host --env-file services/api/.env \
  techyhr-one-dev-api python -m scripts.verify_messaging_access \
  --api-url http://127.0.0.1:8090
```

## Voice profile

The voice package has no server endpoint, so it is an opt-in job image rather than a
permanent daemon. Local models and audio are mounted read-only and no model is
downloaded automatically. Run it with `docker compose ... --profile voice run --rm
voice`; use the documented host workflow when microphone/speaker access is needed.
Groq remains the configured remote response provider; tests must keep it mocked.

Cloudflare Tunnel is intentionally absent because no implemented tunnel configuration
exists. WhatsApp outbound sending is forcibly disabled in Compose.

## Tenant-scoped AI draft worker

AI job discovery remains behind forced RLS. The runtime role cannot scan all tenants,
so launch one worker for each explicitly approved tenant; never use the migration owner
URL for workers. Development uses the deterministic offline backend and produces drafts
only. It never sends WhatsApp messages.

```sh
docker compose --env-file infrastructure/docker/.env.docker \
  -f infrastructure/docker/compose.dev.yml run --rm --no-deps api \
  python -m scripts.run_ai_worker --tenant-id <tenant-uuid>
```

Use `--once` for a single claim attempt. Claims use bounded leases, `SKIP LOCKED`,
conversation advisory locks, bounded exponential retry, and terminal failure after the
configured attempt limit.
