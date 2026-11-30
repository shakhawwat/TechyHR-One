# AI Safety Boundaries

Purpose: document AI safety constraints.

Audience: AI/ML, backend, frontend, and security reviewers.

Related documents: [../api/ai-assistance.md](../api/ai-assistance.md), [../services/ollama-and-llm.md](../services/ollama-and-llm.md).

Implemented principles:

- Suggestions are staff-facing until inserted/sent by a human workflow.
- Workspace insertion copies only customer-safe reply text into the composer.
- Internal reasoning, hidden prompts, and policy internals should not be copied automatically to customers.
- `DraftValidationService` rejects unsafe or unsupported draft content where rules apply.
- Deterministic fallback is available when LLM drafting is disabled or provider validation fails.

Attachment boundary:

- Attachments are for customer and human support-agent inspection.
- The AI does not analyze image bytes.
- The AI must not claim it viewed or understood an image.
- Only safe attachment metadata may be supplied to AI logic.

Current limitation: raw model quality has not been accepted as production-ready in the latest authoritative `PROJECT_STATUS.md`.
