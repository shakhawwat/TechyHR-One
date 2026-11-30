# AI/ML Engineer Handover

Purpose: explain the implemented AI suggestion path and safe-change workflow.

Audience: AI/ML engineers and backend engineers.

Related documents: [../api/ai-assistance.md](../api/ai-assistance.md), [../services/ollama-and-llm.md](../services/ollama-and-llm.md), [../security/ai-safety-boundaries.md](../security/ai-safety-boundaries.md).

## Implemented Path

AI workflow state lives in `backend/app/agents`. Drafting and suggestion text are handled by `SupportDraftingService` in `backend/app/services/support_drafting.py`; provider calls are in `backend/app/services/llm.py`; validation is in `backend/app/services/draft_validation.py`. Workspace suggestions are returned through `GET /tickets/{ticket_id}/workspace`.

## Modes

Deterministic fallback:

```bash
export LLM_DRAFT_ENABLED=false
```

Ollama:

```bash
export LLM_DRAFT_ENABLED=true
export LLM_PROVIDER=ollama
export OLLAMA_BASE_URL=http://127.0.0.1:11434
export OLLAMA_CHAT_MODEL=llama3.2
```

Verify model installation with Ollama outside this repo, for example `ollama list`.

## Safety Rules

- Do not leak hidden policy/source text to customers.
- Do not claim the AI viewed image content.
- Preserve deterministic fallback behavior.
- Add validator tests when changing prompt output expectations.
- Run focused AI tests before broad suites.

Current limitation: latest authoritative status does not accept raw model quality as production-ready.
