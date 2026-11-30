# Frontend Terminology Map

This document tracks technical, implementation-heavy, or developer-oriented terminology currently exposed in the SupportOps AI frontend, and maps them to clean, business-facing, and user-friendly alternatives.

| Current Term | Source/File Reference | Current Meaning | Problem | Recommended Label |
| :--- | :--- | :--- | :--- | :--- |
| **SAAS ADMIN CONSOLE** | [role-aware-sidebar.tsx](file:///home/mithon-hossain/projects/supportops-ai/frontend/src/components/layout/role-aware-sidebar.tsx#L115) | Sidebar subtitle | Sounds like system configuration rather than a business tool. | **Operations Platform** or remove subtitle. |
| **Operations Console** | [top-navigation.tsx](file:///home/mithon-hossain/projects/supportops-ai/frontend/src/components/layout/top-navigation.tsx#L17) | Header eyebrow title | Overly technical phrasing. | **Command Center** (Supervisor) / **Workbench** (Agent) |
| **Employees** | [role-aware-sidebar.tsx](file:///home/mithon-hossain/projects/supportops-ai/frontend/src/components/layout/role-aware-sidebar.tsx#L74) | Sidebar item for agent list | Generic and HR-focused rather than operational. | **Team Directory** or **Support Team** |
| **Queues & Specialties** | [role-aware-sidebar.tsx](file:///home/mithon-hossain/projects/supportops-ai/frontend/src/components/layout/role-aware-sidebar.tsx#L75) | Sidebar item for routing queues | Combines two technical terms. | **Routing & Queues** |
| **Workforce Capacity** | [role-aware-sidebar.tsx](file:///home/mithon-hossain/projects/supportops-ai/frontend/src/components/layout/role-aware-sidebar.tsx#L76) | Sidebar item for agent limits | Sounds like industrial/factory planning. | **Workload & Capacity** |
| **SLA** | [role-aware-sidebar.tsx](file:///home/mithon-hossain/projects/supportops-ai/frontend/src/components/layout/role-aware-sidebar.tsx#L77) | Sidebar item for service level tracking | Acronym-heavy, intimidating. | **Service Levels** or **SLA Monitoring** |
| **Safety** | [role-aware-sidebar.tsx](file:///home/mithon-hossain/projects/supportops-ai/frontend/src/components/layout/role-aware-sidebar.tsx#L78) | Sidebar item for guardrail tracking | Generic, does not mention AI context. | **AI Guardrails** or **AI Safety** |
| **Knowledge** | [role-aware-sidebar.tsx](file:///home/mithon-hossain/projects/supportops-ai/frontend/src/components/layout/role-aware-sidebar.tsx#L58) | Sidebar item mapping to `/dashboard/memory` | Confuses static documentation with dynamic AI memory context. | **Conversation Context** |
| **Evaluations** | [role-aware-sidebar.tsx](file:///home/mithon-hossain/projects/supportops-ai/frontend/src/components/layout/role-aware-sidebar.tsx#L95) | Sidebar item for agent evaluation | Abstract and cold. | **AI Quality** |
| **Development data** | [page.tsx](file:///home/mithon-hossain/projects/supportops-ai/frontend/src/app/dashboard/page.tsx#L73) | Warning alert banner | Explains data source using technical phrasing. | **Simulated Sandbox Data** |
| **Demo Mode** | [page.tsx](file:///home/mithon-hossain/projects/supportops-ai/frontend/src/app/dashboard/page.tsx#L74) | Badge on alert banner | Exposes system state directly. | **Sandbox Mode** or **Simulation** |
| **Development API data** | [page.tsx](file:///home/mithon-hossain/projects/supportops-ai/frontend/src/app/dashboard/page.tsx#L81) | Metric card subtitle / details | Exposes internal system layer. | Omit or replace with **Updated Live** |
| **Safely derived value** | [page.tsx](file:///home/mithon-hossain/projects/supportops-ai/frontend/src/app/dashboard/page.tsx#L104) | Metric card subtitle / details | Exposes engineering safety assurances. | Omit or replace with **Calculated Average** |
| **Single-tenant local workspace** | [role-aware-sidebar.tsx](file:///home/mithon-hossain/projects/supportops-ai/frontend/src/components/layout/role-aware-sidebar.tsx#L128) | Sidebar workspace metadata | Exposes system architecture details. | **Default Workspace** |
| **Agent Runs** | [AppRouter] | Term for AI agent trace events | Sounds like backend test executions. | **AI Agent Runs** or **AI Execution Logs** |
| **Datasets** | [AppRouter] | Term for evaluation datasets | Sounds like databases/raw CSVs. | **Test Cases** or **Regression Datasets** |

