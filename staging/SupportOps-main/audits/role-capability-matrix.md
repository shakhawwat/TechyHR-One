# Role Capability Matrix

Date: 2026-08-01
Repository: `/home/mithon-hossain/projects/supportops-ai`
Branch: `docs/production-handover`
Commit: `06ed33d0a9d67a30961c6e780062456ab69d9143`
Status: Updated after final clean-worktree P0 security verification.

Status vocabulary:

- Implemented
- Partially Implemented
- Missing
- Insecure
- Unable to Verify

## Authoritative Provisioning Policy

- Public callers cannot create users through the generic `/users` API.
- Administrator creation is never available through a public HTTP endpoint.
- Administrators may create `customer`, `support_agent`, `supervisor`, and `administrator` users through the protected generic user API.
- Supervisors may create only `support_agent` users, matching the existing product intent that supervisors staff queues and manage agent capacity.
- Customers continue entering through the existing support-intake/customer workflow, not public generic `/users` self-registration.
- Customers and support agents cannot create users or assign themselves privileged roles.
- Generic user listing, user detail, role changes, activation, and deactivation are administrator-only.
- Test/admin bootstrap setup is performed outside HTTP through explicit service/script helpers.

## Matrix

| Actor | Capability | Backend | Frontend | Test | Secure | Result |
| --- | --- | --- | --- | --- | --- | --- |
| public | create customer | Missing | Missing | Implemented | Yes | Missing |
| public | create support agent | Missing | Missing | Implemented | Yes | Missing |
| public | create supervisor | Missing | Missing | Implemented | Yes | Missing |
| public | create administrator | Missing | Missing | Implemented | Yes | Missing |
| public | inspect another user | Missing | Missing | Implemented | Yes | Missing |
| customer | create customer | Missing | Missing | Implemented | Yes | Missing |
| customer | create support agent | Missing | Missing | Implemented | Yes | Missing |
| customer | create supervisor | Missing | Missing | Implemented | Yes | Missing |
| customer | create administrator | Missing | Missing | Implemented | Yes | Missing |
| customer | update another user | Missing | Missing | Implemented | Yes | Missing |
| customer | change another user's role | Missing | Missing | Implemented | Yes | Missing |
| customer | activate another user | Missing | Missing | Implemented | Yes | Missing |
| customer | deactivate another user | Missing | Missing | Implemented | Yes | Missing |
| customer | reset another user's password | Missing | Missing | Missing | Unable to Verify | Missing |
| customer | inspect another user | Missing | Missing | Implemented | Yes | Missing |
| customer | create support-agent profile | Missing | Missing | Implemented | Yes | Missing |
| customer | update agent profile | Missing | Missing | Implemented | Yes | Missing |
| customer | assign queue membership | Missing | Missing | Implemented | Yes | Missing |
| customer | create queues | Missing | Missing | Implemented | Yes | Missing |
| customer | assign tickets | Missing | Missing | Implemented | Yes | Missing |
| customer | review approvals | Missing | Missing | Implemented | Yes | Missing |
| customer | access analytics | Missing | Missing | Implemented | Yes | Missing |
| customer | access evaluations | Missing | Missing | Implemented | Yes | Missing |
| customer | access knowledge administration | Missing | Missing | Implemented | Yes | Missing |
| support_agent | create customer | Missing | Missing | Implemented | Yes | Missing |
| support_agent | create support agent | Missing | Missing | Implemented | Yes | Missing |
| support_agent | create supervisor | Missing | Missing | Implemented | Yes | Missing |
| support_agent | create administrator | Missing | Missing | Implemented | Yes | Missing |
| support_agent | update another user | Missing | Missing | Implemented | Yes | Missing |
| support_agent | change another user's role | Missing | Missing | Implemented | Yes | Missing |
| support_agent | activate another user | Missing | Missing | Implemented | Yes | Missing |
| support_agent | deactivate another user | Missing | Missing | Implemented | Yes | Missing |
| support_agent | reset another user's password | Missing | Missing | Missing | Unable to Verify | Missing |
| support_agent | inspect another user | Missing | Missing | Implemented | Yes | Missing |
| support_agent | create support-agent profile | Missing | Hidden/redirected | Implemented | Yes | Missing |
| support_agent | update own agent profile availability | Partially Implemented | Missing | Implemented | Yes | Partially Implemented |
| support_agent | update other agent profile | Missing | Hidden/redirected | Implemented | Yes | Missing |
| support_agent | assign queue membership | Missing | Hidden/redirected | Implemented | Yes | Missing |
| support_agent | create queues | Missing | Hidden/redirected | Implemented | Yes | Missing |
| support_agent | assign tickets | Missing | Hidden/redirected | Implemented | Yes | Missing |
| support_agent | review approvals | Missing | Hidden | Implemented | Yes | Missing |
| support_agent | access analytics | Missing | Hidden/redirected | Implemented | Yes | Missing |
| support_agent | access evaluations | Missing | Hidden | Partially Implemented | Yes | Missing |
| support_agent | access knowledge administration | Missing | Hidden | Partially Implemented | Yes | Missing |
| supervisor | create customer | Missing | Missing | Implemented | Yes | Missing |
| supervisor | create support agent | Implemented | Missing | Implemented | Yes | Partially Implemented |
| supervisor | create supervisor | Missing | Missing | Implemented | Yes | Missing |
| supervisor | create administrator | Missing | Missing | Implemented | Yes | Missing |
| supervisor | update another user | Missing | Missing | Implemented | Yes | Missing |
| supervisor | change another user's role | Missing | Missing | Implemented | Yes | Missing |
| supervisor | activate another user | Missing | Missing | Implemented | Yes | Missing |
| supervisor | deactivate another user | Missing | Missing | Implemented | Yes | Missing |
| supervisor | reset another user's password | Missing | Missing | Missing | Unable to Verify | Missing |
| supervisor | inspect another user | Missing | Missing | Implemented | Yes | Missing |
| supervisor | create support-agent profile | Implemented | Missing in Employees; API-backed elsewhere | Implemented | Yes | Partially Implemented |
| supervisor | update agent profile | Implemented | Partially Implemented | Implemented | Yes | Partially Implemented |
| supervisor | assign queue membership | Implemented | Implemented | Implemented | Yes | Implemented |
| supervisor | create queues | Implemented | Partially Implemented | Implemented | Yes | Partially Implemented |
| supervisor | assign tickets | Implemented | Implemented | Implemented | Yes | Implemented |
| supervisor | review approvals | Implemented | Implemented | Implemented | Yes | Implemented |
| supervisor | access analytics | Implemented | Implemented | Implemented | Yes | Implemented |
| supervisor | access evaluations | Missing | Hidden/redirected | Partially Implemented | Yes | Missing |
| supervisor | access knowledge administration | Implemented | Partially Implemented | Partially Implemented | Yes | Partially Implemented |
| administrator | create customer | Implemented | Missing | Implemented | Yes | Partially Implemented |
| administrator | create support agent | Implemented | Missing | Implemented | Yes | Partially Implemented |
| administrator | create supervisor | Implemented | Missing | Implemented | Yes | Partially Implemented |
| administrator | create administrator | Implemented | Missing | Implemented | Yes | Partially Implemented |
| administrator | list users | Implemented | Missing | Implemented | Yes | Partially Implemented |
| administrator | inspect another user | Implemented | Missing | Implemented | Yes | Partially Implemented |
| administrator | update another user | Implemented | Missing | Implemented | Yes | Partially Implemented |
| administrator | change another user's role | Implemented | Missing | Implemented | Yes | Partially Implemented |
| administrator | activate another user | Implemented | Missing | Implemented | Yes | Partially Implemented |
| administrator | deactivate another user | Implemented | Missing | Implemented | Yes | Partially Implemented |
| administrator | reset another user's password | Missing | Missing | Missing | Unable to Verify | Missing |
| administrator | create support-agent profile | Implemented | Missing in Employees; API-backed elsewhere | Implemented | Yes | Partially Implemented |
| administrator | update agent profile | Implemented | Partially Implemented | Implemented | Yes | Partially Implemented |
| administrator | assign queue membership | Implemented | Implemented | Implemented | Yes | Implemented |
| administrator | create queues | Implemented | Partially Implemented | Implemented | Yes | Partially Implemented |
| administrator | assign tickets | Implemented | Implemented | Implemented | Yes | Implemented |
| administrator | review approvals | Implemented | Implemented | Implemented | Yes | Implemented |
| administrator | access analytics | Implemented | Implemented | Implemented | Yes | Implemented |
| administrator | access evaluations | Implemented | Implemented | Implemented | Yes | Implemented |
| administrator | access knowledge administration | Implemented | Implemented | Partially Implemented | Yes | Implemented |

## Notes

- The previous public `/users` vulnerability is closed by backend authorization and adversarial integration tests.
- Frontend provisioning UI remains missing: Employees still has disabled invite/manage actions.
- The protected generic `/users` API still takes an initial password in the request body; proper invitation and one-time setup tokens remain a P1 lifecycle gap.
- Role hiding remains a usability layer only; backend authorization is now authoritative for generic user operations.

