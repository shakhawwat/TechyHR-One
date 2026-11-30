# AI Assistance API

Purpose: document implemented AI workflow and suggestion endpoints.

Audience: AI/ML, backend, and frontend engineers.

Related documents: [../services/ollama-and-llm.md](../services/ollama-and-llm.md), [../security/ai-safety-boundaries.md](../security/ai-safety-boundaries.md).

AI endpoints are implemented in `backend/app/api/v1/ai.py`; workspace suggestions are returned from `GET /tickets/{ticket_id}/workspace`.

| Method | Path | Roles | Purpose |
| --- | --- | --- | --- |
| POST | `/ai/tickets/{ticket_id}/process` | Supervisor | Run AI workflow for a ticket. |
| GET | `/ai/runs/{agent_run_id}` | Staff | Read agent run. |
| GET | `/ai/runs/{agent_run_id}/steps` | Staff | List run steps. |
| GET | `/ai/approvals/{approval_request_id}` and review endpoints | Staff | Read approval and evidence packets. |
| POST | `/ai/approvals/{approval_request_id}/approve` or `/reject` | Supervisor | Decide approval. |

`SupportDraftingService` constructs customer-safe suggestions. It uses
deterministic fallback when `LLM_DRAFT_ENABLED=false` or when provider
validation/failure requires fallback. With `LLM_DRAFT_ENABLED=true`, provider
selection is explicit through `LLM_PROVIDER`: `groq` uses GroqCloud's
OpenAI-compatible chat completions API, while `ollama` remains available for
local/development use.

Attachments are for customer and human support-agent inspection. The AI must not claim it viewed image contents; only safe attachment metadata may be used.
