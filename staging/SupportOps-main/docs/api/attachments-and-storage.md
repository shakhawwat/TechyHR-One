# Attachments And Storage API

Purpose: document upload/download behavior.

Audience: frontend, backend, DevOps, and security engineers.

Related documents: [../services/storage.md](../services/storage.md), [../security/attachment-security.md](../security/attachment-security.md).

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| POST | `/storage/upload` | Authenticated customer or staff | Upload a file and return storage metadata. |
| GET | `/storage/download/{storage_key}` | Authenticated customer or staff | Download authorized attachment content. |

Frontend upload uses `uploadFile()` in `frontend/src/lib/api/client.ts`. Staff and customer downloads use authenticated image helpers. Authorization is enforced by backend storage logic and participant checks.

Limitation: storage is local filesystem based; production object storage is recommended but not implemented.
