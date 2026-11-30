# Data Model

Purpose: summarize persisted entities verified from `backend/app/models`.

Audience: backend, DevOps, and data reviewers.

Related documents: [request lifecycle](request-lifecycle.md), [../operations/database-migrations.md](../operations/database-migrations.md).

Core model groups:

| Group | Models |
| --- | --- |
| Identity | `User`, `Customer`, `SupportAgentProfile` |
| Commerce | `Order`, `OrderItem`, `ShipmentEvent` |
| Support case | `Ticket`, `TicketLifecycleEvent`, `TicketInternalNote`, `CustomerFeedback` |
| Conversation | `Conversation`, `Message`, `MessageAttachment` |
| Assignment | `SupportQueue`, `AgentQueueMembership`, `TicketAssignment`, `TicketAssignmentEvent` |
| AI workflow | `AgentRun`, `AgentStep`, `ApprovalRequest`, `TicketResponseDraft` |
| Knowledge and memory | `KnowledgeDocument`, `KnowledgeChunk`, `ConversationSummary`, `CustomerSupportMemory`, `MemoryEvidenceReference`, `MemoryGenerationEvent` |
| Notifications | `Notification`, `NotificationRecipient`, `NotificationDeliveryAttempt` |
| Evaluation and simulation | `AgentRunEvaluation`, `EvaluationDataset`, `EvaluationCase`, `EvaluationExecution`, `EvaluationCaseResult`, `SimulationRun`, `SimulationScenarioRun` |
| Portal | `CustomerPortalClaim` |

High-level relationships:

```mermaid
erDiagram
  USER ||--o| CUSTOMER : owns
  CUSTOMER ||--o{ ORDER : places
  CUSTOMER ||--o{ TICKET : opens
  TICKET ||--o{ CONVERSATION : has
  CONVERSATION ||--o{ MESSAGE : contains
  MESSAGE ||--o{ MESSAGE_ATTACHMENT : has
  TICKET ||--o{ TICKET_INTERNAL_NOTE : has
  TICKET ||--o{ TICKET_RESPONSE_DRAFT : has
  TICKET ||--o{ AGENT_RUN : triggers
  AGENT_RUN ||--o{ AGENT_STEP : records
  AGENT_RUN ||--o{ APPROVAL_REQUEST : may_require
  SUPPORT_QUEUE ||--o{ TICKET_ASSIGNMENT : receives
  SUPPORT_AGENT_PROFILE ||--o{ TICKET_ASSIGNMENT : assigned
```

Exact columns and constraints are in `backend/app/models` and Alembic versions in `backend/alembic/versions`.
