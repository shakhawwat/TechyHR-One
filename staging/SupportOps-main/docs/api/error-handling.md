# Error Handling

Purpose: document common API error behavior.

Audience: frontend and backend engineers.

Related documents: [README](README.md), [../services/backend-service.md](../services/backend-service.md).

Backend exception handlers in `app/main.py` map:

- `ResourceNotFoundError` -> `404`
- `ResourceConflictError` -> `409`
- `BusinessRuleError` -> `422`
- `DraftValidationError` -> `422` with code `draft_validation_failed`

Authentication and authorization:

- Invalid or expired bearer token -> `401`
- Authenticated user lacking role/scope -> `403`

Frontend `ApiError` normalizes `401`, `403`, `404`, `409`, and `422` into error codes. On staff `401`, the API client clears the staff token and redirects to login unless the caller opts out.
