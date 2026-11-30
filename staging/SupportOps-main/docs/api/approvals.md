# Approvals API

Purpose: document approval inbox and AI approval decision endpoints.

Audience: frontend and backend engineers.

Related documents: [AI assistance](ai-assistance.md).

| Method | Path | Roles | Purpose |
| --- | --- | --- | --- |
| GET | `/approvals` | Staff | Paginated approval inbox. |
| GET | `/ai/approvals/{approval_request_id}` | Staff | Read approval detail. |
| GET | `/ai/approvals/{approval_request_id}/refund-review` | Staff | Refund review packet. |
| GET | `/ai/approvals/{approval_request_id}/payment-issue-review` | Staff | Payment issue review packet. |
| GET | `/ai/approvals/{approval_request_id}/escalation-review` | Staff | Escalation review packet. |
| GET | `/ai/approvals/{approval_request_id}/return-replacement-review` | Staff | Return/replacement review packet. |
| GET | `/ai/approvals/{approval_request_id}/cancellation-review` | Staff | Cancellation review packet. |
| POST | `/ai/approvals/{approval_request_id}/approve` | Supervisor | Approve request. |
| POST | `/ai/approvals/{approval_request_id}/reject` | Supervisor | Reject request. |

Approval decisions can update agent-run/approval state and may create messages depending on service behavior.
