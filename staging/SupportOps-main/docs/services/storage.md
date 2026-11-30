# Storage

Purpose: document attachment storage.

Audience: backend, frontend, DevOps, and security engineers.

Related documents: [../api/attachments-and-storage.md](../api/attachments-and-storage.md), [../security/attachment-security.md](../security/attachment-security.md).

The backend exposes `POST /storage/upload` and `GET /storage/download/{storage_key}`. Upload metadata is associated with messages through `MessageAttachment`. Downloads require authenticated access and backend authorization.

Production limitation: local filesystem storage is not a durable multi-instance storage design. Recommended, not currently implemented: object storage with private buckets, malware scanning, signed download URLs, retention policies, and storage lifecycle management.
