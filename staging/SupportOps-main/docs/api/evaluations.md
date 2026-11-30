# Evaluations API

Purpose: document agent-run evaluation, dataset, and execution endpoints.

Audience: backend, frontend, and AI/ML engineers.

Related documents: [AI assistance](ai-assistance.md), [../handover/ai-ml-engineer.md](../handover/ai-ml-engineer.md).

Implemented in `backend/app/api/v1/evaluations.py`.

Endpoint areas:

- Agent-run evaluation: `POST/GET /evaluations/agent-runs/{agent_run_id}`, `/current`, `/history`.
- Datasets: `GET/POST /evaluations/datasets`, `GET /evaluations/datasets/{dataset_id}`, `POST /cases`, `POST /activate`.
- Execution: `POST /evaluations/datasets/{dataset_id}/execute`, alias `/executions`, `GET /evaluations/executions`, `GET /evaluations/executions/{execution_id}`, `GET /results`.

Backend role dependencies are staff/supervisor mixed: agent-run evaluation endpoints call explicit staff checks, final evaluation actions require supervisor/admin, and dataset/execution operations use `SupervisorUser`. Current frontend evaluation pages are administrator-gated, which is stricter than the backend for those pages.
