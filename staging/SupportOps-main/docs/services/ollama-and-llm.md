# LLM Providers

Purpose: document production and local LLM provider configuration.

Audience: AI/ML, backend, and DevOps engineers.

Related documents: [../api/ai-assistance.md](../api/ai-assistance.md), [../security/ai-safety-boundaries.md](../security/ai-safety-boundaries.md).

Implemented settings are in `backend/app/core/config.py`.

Production GroqCloud path:

- `LLM_DRAFT_ENABLED`
- `LLM_PROVIDER`
- `GROQ_API_KEY`
- `GROQ_BASE_URL`
- `GROQ_CHAT_MODEL`
- `GROQ_TIMEOUT_SECONDS`
- `LLM_TEMPERATURE`
- `LLM_MAX_CONTEXT_CHUNKS`
- `LLM_MAX_KNOWLEDGE_CHARACTERS`

Example, without real secret values:

```bash
export LLM_DRAFT_ENABLED=true
export LLM_PROVIDER=groq
export GROQ_BASE_URL=https://api.groq.com/openai/v1
export GROQ_CHAT_MODEL=<configured-groq-model>
export GROQ_API_KEY=<set-outside-git>
```

GroqCloud requires outbound HTTPS `443` from the backend. If Groq fails,
SupportOps uses the existing deterministic drafting fallback; it does not
silently route production customer content to Ollama.

Optional local/development Ollama path:

- `OLLAMA_BASE_URL`
- `OLLAMA_CHAT_MODEL`
- `OLLAMA_TIMEOUT_SECONDS`
- `OLLAMA_KEEP_ALIVE`

Deterministic fallback:

```bash
export LLM_DRAFT_ENABLED=false
```

Ollama is preserved, but it is used only when explicitly selected:

```bash
export LLM_DRAFT_ENABLED=true
export LLM_PROVIDER=ollama
export OLLAMA_BASE_URL=http://127.0.0.1:11434
export OLLAMA_CHAT_MODEL=llama3.2
```

Port `11434` is local/development-only and is not a production network
dependency when `LLM_PROVIDER=groq`.

Recommended, not currently implemented: production-grade model observability, latency SLOs, model registry, prompt rollout gates, and scenario-quality dashboards.
