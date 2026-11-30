| Variable | Surface | Required | Default | Example value | Source | Mismatch |
| --- | --- | --- | --- | --- | --- | --- |
| `APP_NAME` | backend | no | `SupportOps AI API` | `SupportOps AI API` | `backend/app/core/config.py`, `backend/.env.example` | no |
| `APP_VERSION` | backend | no | `0.1.0` | `0.1.0` | `backend/app/core/config.py`, `backend/.env.example` | no |
| `APP_DESCRIPTION` | backend | no | `AI-powered customer-support operations platform.` | `AI-powered customer-support operations platform.` | `backend/app/core/config.py`, `backend/.env.example` | no |
| `ENVIRONMENT` | backend | no | `development` | `development` | `backend/app/core/config.py`, `backend/.env.example` | no |
| `DEBUG` | backend | no | `true` | `true` | `backend/app/core/config.py`, `backend/.env.example` | no |
| `API_V1_PREFIX` | backend | no | `/api/v1` | `/api/v1` | `backend/app/core/config.py`, `backend/.env.example` | no |
| `CORS_ALLOWED_ORIGINS` | backend | no | localhost origins | `["http://localhost:3000","http://127.0.0.1:3000"]` | `backend/app/core/config.py`, `backend/.env.example` | no |
| `POSTGRES_USER` | backend | no | `supportops` | `supportops` | `backend/app/core/config.py`, `backend/.env.example`, `docker-compose.yml` | no |
| `POSTGRES_PASSWORD` | backend | no | `supportops_password` | `supportops_password` | `backend/app/core/config.py`, `backend/.env.example`, `docker-compose.yml` | fixed |
| `POSTGRES_DB` | backend | no | `supportops_db` | `supportops_db` | `backend/app/core/config.py`, `backend/.env.example`, `docker-compose.yml` | no |
| `POSTGRES_HOST` | backend | no | `localhost` | `localhost` for host-run backend | `backend/app/core/config.py`, `backend/.env.example` | note: Docker service-name context differs |
| `POSTGRES_PORT` | backend | no | `5432` | `5432` | `backend/app/core/config.py`, `backend/.env.example`, `docker-compose.yml` | no |
| `REDIS_HOST` | backend | no | `localhost` | `localhost` for host-run backend | `backend/app/core/config.py`, `backend/.env.example` | note: Docker service-name context differs |
| `REDIS_PORT` | backend | no | `6379` | `6379` | `backend/app/core/config.py`, `backend/.env.example`, `docker-compose.yml` | no |
| `REDIS_DB` | backend | no | `0` | `0` | `backend/app/core/config.py`, `backend/.env.example` | no |
| `JWT_SECRET_KEY` | backend | yes | none | `replace_with_a_secure_random_secret` | `backend/app/core/config.py`, `backend/.env.example` | no |
| `JWT_ALGORITHM` | backend | no | `HS256` | `HS256` | `backend/app/core/config.py`, `backend/.env.example` | no |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | backend | no | `30` | `30` | `backend/app/core/config.py`, `backend/.env.example` | no |
| `EMBEDDING_PROVIDER` | backend | no | `deterministic` | `deterministic` | `backend/app/core/config.py`, `backend/.env.example` | no |
| `EMBEDDING_MODEL` | backend | no | `deterministic-hash-v1` | `deterministic-hash-v1` | `backend/app/core/config.py`, `backend/.env.example` | no |
| `EMBEDDING_DIMENSION` | backend | no | `384` | `384` | `backend/app/core/config.py`, `backend/.env.example` | no |
| `LOCAL_EMBEDDING_MODEL` | backend | no | `sentence-transformers/all-MiniLM-L6-v2` | `sentence-transformers/all-MiniLM-L6-v2` | `backend/app/core/config.py`, `backend/.env.example` | no |
| `LOCAL_EMBEDDING_DEVICE` | backend | no | `cpu` | `cpu` | `backend/app/core/config.py`, `backend/.env.example` | no |
| `LOCAL_EMBEDDING_BATCH_SIZE` | backend | no | `32` | `32` | `backend/app/core/config.py`, `backend/.env.example` | no |
| `LLM_PROVIDER` | backend | no | `ollama` | `ollama` | `backend/app/core/config.py`, `backend/.env.example` | no |
| `OLLAMA_BASE_URL` | backend | no | `http://localhost:11434` | `http://localhost:11434` | `backend/app/core/config.py`, `backend/.env.example` | no |
| `OLLAMA_CHAT_MODEL` | backend | no | `llama3.2` | `llama3.2` | `backend/app/core/config.py`, `backend/.env.example` | no |
| `OLLAMA_TIMEOUT_SECONDS` | backend | no | `120` | `120` | `backend/app/core/config.py`, `backend/.env.example` | no |
| `OLLAMA_KEEP_ALIVE` | backend | no | `10m` | `10m` | `backend/app/core/config.py`, `backend/.env.example` | no |
| `LLM_TEMPERATURE` | backend | no | `0.2` | `0.2` | `backend/app/core/config.py`, `backend/.env.example` | no |
| `LLM_MAX_CONTEXT_CHUNKS` | backend | no | `3` | `3` | `backend/app/core/config.py`, `backend/.env.example` | no |
| `LLM_MAX_KNOWLEDGE_CHARACTERS` | backend | no | `5000` | `5000` | `backend/app/core/config.py`, `backend/.env.example` | no |
| `LLM_DRAFT_ENABLED` | backend | no | `true` | `true` | `backend/app/core/config.py`, `backend/.env.example` | no |
| `NEXT_PUBLIC_API_BASE_URL` | frontend | yes | none | `http://127.0.0.1:8000` | `frontend/src/config/env.ts`, `frontend/.env.example` | no |
