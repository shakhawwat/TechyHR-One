# Troubleshooting

Purpose: record common local failures and fixes.

Audience: all engineers.

Related documents: [local development](local-development.md), [testing](testing.md).

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| Settings error for `DEBUG=release` | `DEBUG` must parse as boolean | `export DEBUG=false` |
| Backend cannot connect to DB | PostgreSQL not running or wrong host/port | Start Compose services and check `pg_isready` |
| Frontend upload returns 404 | API base URL has stale `/api/v1` suffix | Use `NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000` |
| Support agent sees analytics 403 | Unauthorized hook mounted | Gate query by confirmed role before mount |
| `MissingGreenlet` | Lazy async ORM relationship during serialization | Eager load or map DTO while session is open |
| Podman static-dir mismatch | Snap shell environment conflict | Use safe Compose environment workaround from `PROJECT_STATUS.md` |
