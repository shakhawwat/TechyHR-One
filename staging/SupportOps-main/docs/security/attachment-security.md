# Attachment Security

Purpose: document implemented and missing attachment controls.

Audience: frontend, backend, DevOps, and security reviewers.

Related documents: [../api/attachments-and-storage.md](../api/attachments-and-storage.md), [../services/storage.md](../services/storage.md).

Implemented:

- Uploads require authenticated staff or customer session.
- Downloads require authenticated access.
- Customer access is limited by customer/ticket relationship.
- Staff access follows backend authorization checks.
- Frontend downloads attach bearer tokens rather than exposing public URLs.

Known limitations:

- Local filesystem storage is not a production-grade multi-instance storage layer.
- Malware scanning is not currently implemented.
- Signed expiring URLs are not currently implemented.
- File retention/lifecycle policy is not currently implemented.

Recommended, not currently implemented: content scanning, size/type allowlist hardening, object storage, immutable audit logs, and quarantine workflow.
