# Environment Variables

Purpose: authoritative environment variable inventory based on source and examples.

Audience: DevOps, backend, frontend, and AI/ML engineers.

Related documents: [deployment](deployment.md), [../security/secrets-and-production-checklist.md](../security/secrets-and-production-checklist.md).

| Variable | Service | Required | Default/source | Development example | Secret | Code location |
| --- | --- | --- | --- | --- | --- | --- |
| `APP_NAME` | backend | No | `SupportOps AI API` | Same | No | `backend/app/core/config.py` |
| `APP_VERSION` | backend | No | `0.1.0` | Same | No | `backend/app/core/config.py` |
| `APP_DESCRIPTION` | backend | No | Text default | Same | No | `backend/app/core/config.py` |
| `ENVIRONMENT` | backend | No | `development` | `development` or `test` | No | `backend/app/core/config.py` |
| `DEBUG` | backend | No | `true` | `false` | No | `backend/app/core/config.py` |
| `AUTH_DIAGNOSTICS_ENABLED` | backend | No | `false` | `true` only for local debugging | No | `backend/app/core/config.py`, `backend/app/main.py` |
| `API_V1_PREFIX` | backend | No | `/api/v1` | Present but routers are mounted at root | No | `backend/app/core/config.py` |
| `CORS_ALLOWED_ORIGINS` | backend | No | localhost origins | JSON list | No | `backend/app/core/config.py` |
| `NOTIFICATION_DEFAULT_PAGE_SIZE` | backend | No | `50` | `50` | No | `backend/app/core/config.py` |
| `NOTIFICATION_MAX_PAGE_SIZE` | backend | No | `100` | `100` | No | `backend/app/core/config.py` |
| `CUSTOMER_PORTAL_CLAIM_TTL_MINUTES` | backend | No | `20` | `20` | No | `backend/app/core/config.py` |
| `SLA_WARNING_FRACTION` | backend | No | `0.75` | `0.75` | No | `backend/app/core/config.py` |
| `SLA_URGENT_WARNING_FRACTION` | backend | No | `0.50` | `0.50` | No | `backend/app/core/config.py` |
| `CONVERSATION_SUMMARY_TTL_DAYS` | backend | No | `30` | `30` | No | `backend/app/core/config.py` |
| `CUSTOMER_MEMORY_DEFAULT_TTL_DAYS` | backend | No | `90` | `90` | No | `backend/app/core/config.py` |
| `CUSTOMER_MEMORY_PREFERENCE_TTL_DAYS` | backend | No | `365` | `365` | No | `backend/app/core/config.py` |
| `RECURRING_ISSUE_WINDOW_DAYS` | backend | No | `90` | `90` | No | `backend/app/core/config.py` |
| `RECENT_RESOLUTION_WINDOW_DAYS` | backend | No | `180` | `180` | No | `backend/app/core/config.py` |
| `SUPPORT_CONTEXT_MAX_RELATED_TICKETS` | backend | No | `5` | `5` | No | `backend/app/core/config.py` |
| `SUPPORT_CONTEXT_MAX_UNRESOLVED_TICKETS` | backend | No | `5` | `5` | No | `backend/app/core/config.py` |
| `SUPPORT_CONTEXT_MAX_RECENT_RESOLUTIONS` | backend | No | `3` | `3` | No | `backend/app/core/config.py` |
| `SUPPORT_CONTEXT_MAX_MEMORIES` | backend | No | `10` | `10` | No | `backend/app/core/config.py` |
| `SUPPORT_CONTEXT_MAX_SUMMARY_CHARACTERS` | backend | No | `4000` | `4000` | No | `backend/app/core/config.py` |
| `SUPPORT_CONTEXT_MEMORY_CONFIDENCE_THRESHOLD` | backend | No | `0.70` | `0.70` | No | `backend/app/core/config.py` |
| `ANALYTICS_DEFAULT_WINDOW_DAYS` | backend | No | `30` | `30` | No | `backend/app/core/config.py` |
| `ANALYTICS_CACHE_TTL_SECONDS` | backend | No | `60` | `60` | No | `backend/app/core/config.py` |
| `TRACE_MAX_EVENTS` | backend | No | `200` | `200` | No | `backend/app/core/config.py` |
| `EVALUATION_MAX_CASES_PER_EXECUTION` | backend | No | `500` | `500` | No | `backend/app/core/config.py` |
| `EVALUATION_DEFAULT_PAGE_SIZE` | backend | No | `25` | `25` | No | `backend/app/core/config.py` |
| `EVALUATION_MAX_PAGE_SIZE` | backend | No | `100` | `100` | No | `backend/app/core/config.py` |
| `POSTGRES_USER` | backend/compose | No | `supportops` | `supportops` | No | config, `.env.example`, compose |
| `POSTGRES_PASSWORD` | backend/compose | No | Compose/example placeholder | Replace with secret value outside git | Yes | config, `.env.example`, compose |
| `POSTGRES_DB` | backend/compose | No | `supportops_db` | `supportops_db` | No | config, `.env.example`, compose |
| `POSTGRES_HOST` | backend | No | `localhost` | `localhost` | No | config |
| `POSTGRES_PORT` | backend/compose | No | `5432` | `5432` | No | config, compose |
| `REDIS_HOST` | backend | No | `localhost` | `localhost` | No | config |
| `REDIS_PORT` | backend/compose | No | `6379` | `6379` | No | config, compose |
| `REDIS_DB` | backend | No | `0` | `0` | No | config |
| `JWT_SECRET_KEY` | backend | Yes | None | `YOUR_SECRET_KEY` | Yes | config/security |
| `JWT_ALGORITHM` | backend | No | `HS256` | `HS256` | No | config/security |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | backend | No | `30` | `30` | No | config/security |
| `STAFF_INVITATION_URL_BASE` | backend | No | `http://localhost:3000` | Frontend application origin; invitation links append `/invite/accept?token=...` | No | `backend/app/core/config.py`, `backend/app/services/staff_invitation_delivery.py` |
| `STAFF_INVITATION_EMAIL_PROVIDER` | backend | No | `copy_link` | `copy_link` or `resend` | No | `backend/app/core/config.py`, `backend/app/services/staff_invitation_delivery.py` |
| `RESEND_API_KEY` | backend | Required only when `STAFF_INVITATION_EMAIL_PROVIDER=resend` | None | Set outside git | Yes | `backend/app/core/config.py`, `backend/app/services/staff_invitation_delivery.py` |
| `EMAIL_FROM` | backend | Required only when `STAFF_INVITATION_EMAIL_PROVIDER=resend` | None | `SupportOps <support@example.com>` | No | `backend/app/core/config.py`, `backend/app/services/staff_invitation_delivery.py` |
| `EMAIL_TIMEOUT_SECONDS` | backend | No | `10` | `10` | No | `backend/app/core/config.py`, `backend/app/services/staff_invitation_delivery.py` |
| `STORAGE_PROVIDER` | backend | No | `local` | `local` or `object`/`s3` | No | `backend/app/core/config.py`, `backend/app/services/storage.py` |
| `LOCAL_STORAGE_DIR` | backend | No | `/tmp/supportops_storage` | Mounted local path for development/tests | No | `backend/app/core/config.py`, `backend/app/services/storage.py` |
| `OBJECT_STORAGE_BUCKET` | backend | Required when object storage enabled | None | Private bucket/container name | No | `backend/app/core/config.py`, `backend/app/services/storage.py` |
| `OBJECT_STORAGE_REGION` | backend | No | None | Provider region | No | `backend/app/core/config.py`, `backend/app/services/storage.py` |
| `OBJECT_STORAGE_ENDPOINT_URL` | backend | No | None | S3-compatible endpoint URL | No | `backend/app/core/config.py`, `backend/app/services/storage.py` |
| `OBJECT_STORAGE_ACCESS_KEY_ID` | backend | Provider-dependent | None | Set outside git | Yes | `backend/app/core/config.py`, `backend/app/services/storage.py` |
| `OBJECT_STORAGE_SECRET_ACCESS_KEY` | backend | Provider-dependent | None | Set outside git | Yes | `backend/app/core/config.py`, `backend/app/services/storage.py` |
| `OBJECT_STORAGE_SESSION_TOKEN` | backend | No | None | Set outside git if needed | Yes | `backend/app/core/config.py`, `backend/app/services/storage.py` |
| `OBJECT_STORAGE_KEY_PREFIX` | backend | No | empty | Environment/app prefix | No | `backend/app/core/config.py`, `backend/app/services/storage.py` |
| `OBJECT_STORAGE_PRESIGN_EXPIRY_SECONDS` | backend | No | `300` | Short-lived signed URL duration | No | `backend/app/core/config.py`, `backend/app/services/storage.py` |
| `EMBEDDING_PROVIDER` | backend | No | `deterministic` | `deterministic` | No | config |
| `EMBEDDING_MODEL` | backend | No | `deterministic-hash-v1` | Same | No | config |
| `EMBEDDING_DIMENSION` | backend | No | `384` | `384` | No | config |
| `KNOWLEDGE_VECTOR_WEIGHT` | backend | No | `0.65` | `0.65` | No | `backend/app/core/config.py` |
| `KNOWLEDGE_LEXICAL_WEIGHT` | backend | No | `0.35` | `0.35` | No | `backend/app/core/config.py` |
| `KNOWLEDGE_MIN_VECTOR_SCORE` | backend | No | `0.10` | `0.10` | No | `backend/app/core/config.py` |
| `KNOWLEDGE_MIN_HYBRID_SCORE` | backend | No | `0.08` | `0.08` | No | `backend/app/core/config.py` |
| `LOCAL_EMBEDDING_MODEL` | backend | No | `sentence-transformers/all-MiniLM-L6-v2` | Same; requires optional `backend/requirements-ml.txt` when local provider is selected | No | config |
| `LOCAL_EMBEDDING_DEVICE` | backend | No | `cpu` | `cpu` | No | config |
| `LOCAL_EMBEDDING_BATCH_SIZE` | backend | No | `32` | `32` | No | config |
| `LLM_PROVIDER` | backend | No | `groq` | `groq` for production, `ollama` for local/dev | No | config |
| `GROQ_API_KEY` | backend | Required when `LLM_PROVIDER=groq` | None | Set outside git | Yes | `backend/app/core/config.py`, `backend/app/services/llm.py` |
| `GROQ_BASE_URL` | backend | No | `https://api.groq.com/openai/v1` | Same | No | `backend/app/core/config.py`, `backend/app/services/llm.py` |
| `GROQ_CHAT_MODEL` | backend | Required when `LLM_PROVIDER=groq` | None | Configured Groq model ID | No | `backend/app/core/config.py`, `backend/app/services/llm.py` |
| `GROQ_TIMEOUT_SECONDS` | backend | No | `120` | `120` | No | `backend/app/core/config.py`, `backend/app/services/llm.py` |
| `OLLAMA_BASE_URL` | backend | No | `http://localhost:11434` | `http://127.0.0.1:11434` | No | config |
| `OLLAMA_CHAT_MODEL` | backend | No | `llama3.2` | Installed model name | No | config |
| `OLLAMA_TIMEOUT_SECONDS` | backend | No | `120` | `120` | No | config |
| `OLLAMA_KEEP_ALIVE` | backend | No | `10m` | `10m` | No | config |
| `LLM_TEMPERATURE` | backend | No | `0.2` | `0.2` | No | config |
| `LLM_MAX_CONTEXT_CHUNKS` | backend | No | `3` | `3` | No | config |
| `LLM_MAX_KNOWLEDGE_CHARACTERS` | backend | No | `5000` | `5000` | No | config |
| `LLM_DRAFT_ENABLED` | backend/tests | No | `true`; tests set `false` | `false` for deterministic local runs | No | config, tests |
| `SIMULATION_MODE` | backend | No | unset | `true` for simulation-only paths | No | simulations/support request |
| `NEXT_PUBLIC_API_BASE_URL` | frontend | Yes | None | `http://127.0.0.1:8000` | No | `frontend/src/config/env.ts` |
| `E2E_PORT` | frontend tests | No | `3100` | `3100` | No | `frontend/playwright.config.ts` |
| `PLAYWRIGHT_BASE_URL` | frontend tests | No | `http://127.0.0.1:${E2E_PORT}` | local URL | No | `frontend/playwright.config.ts` |
| `PLAYWRIGHT_API_BASE_URL` | frontend tests | No | `http://127.0.0.1:8000` | backend URL | No | Playwright config/spec |

Do not publish real `.env` values in documentation.
