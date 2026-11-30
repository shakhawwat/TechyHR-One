# Brilliant PBX integration foundation

This module is a disabled-by-default adapter contract and deterministic local simulator.
It does **not** connect to Brilliant, place telephone calls, register SIP extensions, or
accept public webhooks.

Brilliant PBX is the hosted business phone system; Brilliant Connect and Brilliant
Desktop are documented extension clients. The public product page distinguishes PBX
Lite (self-registration, starting extensions, IVR/call groups/CDR) from enterprise PBX
(requirements-based channels, CRM integration/API, recording and onsite SIP trunks).
An advertised feature does not establish a public endpoint, credential format, webhook,
or third-party media-control contract.

Official references:

- https://pbx.brilliant.com.bd/
- https://brilliant.com.bd/pbx
- https://pbx.brilliant.com.bd/Report/Content/PDF/Brilliant%20PBX%20FAQ.pdf

## Capability matrix

| Capability | Provider status | Local simulator |
|---|---|---|
| Call lifecycle events | Unverified | Simulated only |
| Call history/CDR | Verified supported through portal/CSV | Simulated only |
| Extension directory/management | Verified supported through portal | Simulated only |
| Programmatic dial/answer/transfer | Unverified | Simulated only |
| Webhook delivery/authentication | Unverified | Simulated only, internal proof |
| Enterprise onsite SIP trunk | Verified supported as a product capability | Not simulated as SIP |
| External real-time media stream | Unverified | Disabled |
| AI call control | Unverified | Disabled |

No public API schema or webhook-verification scheme was established. The CDR guide
describes caller, callee, date/time and duration plus CSV download, but does not define
exact headers, encoding or timestamp format. `BrilliantCdrImporter` therefore remains
an interface; actual CSV compatibility is not claimed.

## Simulator and persistence

Synthetic extensions are `1001` HR caller, `1002` HR support, `1003` customer support,
and `1004` supervisor. The simulator covers inbound/outbound, ringing, answer,
completion, missed, busy, rejected, failed, transfer, duplicate and out-of-order events.
Server-owned provider-account mappings resolve the tenant. Events pass through the
existing state machine and `PostgresVoiceRepository`, including RLS, optimistic versions,
atomic session/event writes and source-event deduplication.

Run all tests from `services/voice` with the local PostgreSQL test URLs configured:

```text
ENVIRONMENT=test DATABASE_URL=... MIGRATION_DATABASE_URL=... ../api/.venv/bin/pytest -q
```

Run one persisted simulation for an existing active test membership:

```text
PYTHONPATH=.:../api DATABASE_URL=... ../api/.venv/bin/python -m voice_service.providers.brilliant.demo --tenant-id <tenant-uuid> --user-id <active-user-uuid>
```

The command prints only the opaque local call ID, final state and persistence result.

## Future live prerequisites

A live integration requires an authorized Brilliant PBX account and suitable package,
configured extensions, provider-approved API and webhook specifications where needed,
approved SIP/media access for interactive AI, server-side credential storage, explicit
account-to-tenant mapping, cost/balance controls, and separate permission before any
chargeable call. Real-time media must remain disabled until Brilliant formally confirms
and documents an authorized interface; CDRs or recordings are not interactive media.
