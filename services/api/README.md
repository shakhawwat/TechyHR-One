# TechyHR One API

Python 3.12 FastAPI foundation with PostgreSQL tenant isolation.

Copy the root `.env.example` to `.env`, start the development database, then run
`uv run alembic upgrade head` and `uv run pytest`. Migration commands use the
owner URL; the application and tests use the restricted runtime URL.

Health, readiness, and the signed WhatsApp webhook callback are public routes.
Messaging application routes require a verified authentication adapter, active tenant
membership, transaction-local RLS context, and role/assignment authorization.

## Messaging and WhatsApp

Step 08M adds tenant-secured conversations, messages, assignments, delivery states,
webhook deduplication, and an outbound WhatsApp Cloud API adapter. Live sending is
disabled by default. Configure the placeholder fields documented in the root
`.env.example` only in a private local or deployment environment.

Authenticated routes are under
`/api/v1/tenants/{tenant_id}/messaging/conversations`. The Meta callback is
`GET/POST /api/v1/webhooks/whatsapp`. POST callbacks require an HMAC-SHA256 signature
over the exact raw body. Free-form outbound text is rejected outside the 24-hour
customer-service window; an approved template name and language are then required.

Tests mock all Meta traffic. No test sends a live WhatsApp message.

Keycloak application access requires an RS256 access token with the exact configured
issuer, the `techyhr-api` audience, and the configured browser client's `azp`. The
runtime resolves only an active provisioned issuer-qualified subject; tenant and role
authorization still come from PostgreSQL membership and forced RLS. With the API running
locally, `python -m scripts.verify_messaging_access` performs a browser PKCE login and a
read-only messaging request without printing its token.

`scripts.send_whatsapp_template_test` is the guarded path for a later explicitly
authorized live test. It refuses production, refuses while WhatsApp is disabled, requires
an authorization flag, and sends only through an existing tenant conversation and the
authenticated messaging API.

For a first opted-in test recipient, `scripts.initiate_whatsapp_test_conversation`
performs browser PKCE authentication, reads the recipient through hidden terminal input,
requires explicit creation and opt-in/allowlist confirmations, and creates or reuses the
single matching tenant-scoped conversation without sending a message. Its returned
conversation ID is the input to `scripts.send_whatsapp_template_test`.

## Development tenant provisioning

Tenant provisioning is a local operator command and has no HTTP route. It is restricted
to the single approved development organization, Techy Fellow Limited. Configure a
trusted OIDC issuer and public client privately. The command opens the provider's browser
login using Authorization Code flow with S256 PKCE, keeps the access token in memory,
and derives an issuer-qualified subject only after UserInfo accepts it. It never accepts
a manually entered subject or prints an access token:

```text
export TECHYHR_PROVISIONING_OPERATOR='<authorized local operator reference>'
.venv/bin/python -m scripts.provision_development_tenant \
  --authorize-development-provisioning
```

The command refuses production, serializes concurrent attempts, rejects conflicting
tenant/user/membership state, is idempotent for an already-correct result, and writes a
sanitized tenant audit event in the same transaction. It never creates passwords.
