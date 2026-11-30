import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db_session
from app.core.tenant_context import (
    TenantAdministratorContext,
    TenantStaffContext,
    TenantSupervisorContext,
)
from app.models.action_execution import ActionExecutionStatus
from app.schemas.ai_control import (
    ActionPolicyRead,
    ActionPolicyUpdate,
    WorkspaceAISettingsRead,
    WorkspaceAISettingsUpdate,
)
from app.schemas.agent import (
    AgentProcessRequest,
    AgentRunRead,
    AgentStepRead,
    EscalationApprovalReviewRead,
    CancellationApprovalReviewRead,
    ApprovalDecisionRequest,
    ApprovalDecisionResponse,
    ApprovalRequestRead,
    PaymentIssueApprovalReviewRead,
    RefundApprovalReviewRead,
    ReturnReplacementApprovalReviewRead,
)
from app.schemas.tool_execution import (
    AIActivityFeedRead,
    ActionExecutionDetailRead,
    ActionExecutionListRead,
    ToolDefinitionRead,
    ToolExecutionResult,
)
from app.services.agent_run import AgentRunService
from app.services.agent_workflow import AgentWorkflowService
from app.services.action_execution import ActionExecutionService
from app.services.ai_configuration import AIConfigurationService
from app.services.approval import ApprovalService
from app.services.tool_registry import DEFAULT_TOOL_REGISTRY


router = APIRouter(
    prefix="/ai",
    tags=["AI Operations"],
)

DatabaseSession = Annotated[
    AsyncSession,
    Depends(get_db_session),
]


@router.get(
    "/tools",
    response_model=list[ToolDefinitionRead],
)
async def list_ai_tools(
    auth_context: TenantAdministratorContext,
) -> list[ToolDefinitionRead]:
    _ = auth_context
    return DEFAULT_TOOL_REGISTRY.catalog()


@router.get(
    "/executions",
    response_model=ActionExecutionListRead,
)
async def list_action_executions(
    session: DatabaseSession,
    auth_context: TenantStaffContext,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
    execution_status: Annotated[
        ActionExecutionStatus | None,
        Query(alias="status"),
    ] = None,
    tool_name: str | None = None,
    action_type: str | None = None,
    conversation_id: uuid.UUID | None = None,
    ticket_id: uuid.UUID | None = None,
    agent_run_id: uuid.UUID | None = None,
) -> ActionExecutionListRead:
    return await ActionExecutionService(session).list(
        tenant_id=auth_context.tenant.id,
        page=page,
        page_size=page_size,
        status=execution_status,
        tool_name=tool_name,
        action_type=action_type,
        conversation_id=conversation_id,
        ticket_id=ticket_id,
        agent_run_id=agent_run_id,
    )


@router.get(
    "/executions/{execution_id}",
    response_model=ActionExecutionDetailRead,
)
async def get_action_execution(
    execution_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> ActionExecutionDetailRead:
    service = ActionExecutionService(session)
    execution = await service.get(
        execution_id,
        tenant_id=auth_context.tenant.id,
    )
    return service.detail(execution)


@router.post(
    "/executions/{execution_id}/resume",
    response_model=ToolExecutionResult,
)
async def resume_action_execution(
    execution_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
) -> ToolExecutionResult:
    service = ActionExecutionService(session)
    execution = await service.get(
        execution_id,
        tenant_id=auth_context.tenant.id,
    )
    from app.services.action_executor import ActionExecutor

    return await ActionExecutor(session).resume_execution(
        execution,
        resumed_by_id=auth_context.user.id,
    )


@router.get(
    "/activity",
    response_model=AIActivityFeedRead,
)
async def get_ai_activity(
    session: DatabaseSession,
    auth_context: TenantStaffContext,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> AIActivityFeedRead:
    return await ActionExecutionService(session).activity(
        tenant_id=auth_context.tenant.id,
        limit=limit,
    )


@router.post(
    "/tickets/{ticket_id}/process",
    response_model=AgentRunRead,
    status_code=status.HTTP_201_CREATED,
)
async def process_ticket(
    ticket_id: uuid.UUID,
    payload: AgentProcessRequest,
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
) -> AgentRunRead:
    agent_run = await AgentWorkflowService(
        session,
    ).process_ticket(
        ticket_id=ticket_id,
        payload=payload,
        initiated_by_id=auth_context.user.id,
        tenant_id=auth_context.tenant.id,
    )

    return AgentRunRead.model_validate(agent_run)


@router.get(
    "/configuration",
    response_model=WorkspaceAISettingsRead,
)
async def get_ai_configuration(
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> WorkspaceAISettingsRead:
    return await AIConfigurationService(
        session,
    ).get_effective_ai_configuration(
        tenant=auth_context.tenant,
    )


@router.patch(
    "/configuration",
    response_model=WorkspaceAISettingsRead,
)
async def update_ai_configuration(
    payload: WorkspaceAISettingsUpdate,
    session: DatabaseSession,
    auth_context: TenantAdministratorContext,
) -> WorkspaceAISettingsRead:
    return await AIConfigurationService(
        session,
    ).update_ai_settings(
        tenant=auth_context.tenant,
        payload=payload,
    )


@router.get(
    "/action-policies",
    response_model=list[ActionPolicyRead],
)
async def list_ai_action_policies(
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> list[ActionPolicyRead]:
    return await AIConfigurationService(
        session,
    ).list_action_policies(
        tenant=auth_context.tenant,
    )


@router.patch(
    "/action-policies/{action_type}",
    response_model=ActionPolicyRead,
)
async def update_ai_action_policy(
    action_type: str,
    payload: ActionPolicyUpdate,
    session: DatabaseSession,
    auth_context: TenantAdministratorContext,
) -> ActionPolicyRead:
    return await AIConfigurationService(
        session,
    ).update_action_policy(
        tenant=auth_context.tenant,
        action_type=action_type,
        payload=payload,
    )


@router.get(
    "/runs/{agent_run_id}",
    response_model=AgentRunRead,
)
async def get_agent_run(
    agent_run_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> AgentRunRead:
    agent_run = await AgentRunService(session).get_run(
        agent_run_id,
        tenant_id=auth_context.tenant.id,
    )

    return AgentRunRead.model_validate(agent_run)


@router.get(
    "/runs/{agent_run_id}/steps",
    response_model=list[AgentStepRead],
)
async def list_agent_run_steps(
    agent_run_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> list[AgentStepRead]:
    steps = await AgentRunService(session).list_steps(
        agent_run_id,
        tenant_id=auth_context.tenant.id,
    )

    return [
        AgentStepRead.model_validate(step)
        for step in steps
    ]


@router.get(
    "/approvals/{approval_request_id}",
    response_model=ApprovalRequestRead,
)
async def get_approval_request(
    approval_request_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> ApprovalRequestRead:
    approval = await AgentRunService(session).get_approval(
        approval_request_id,
        tenant_id=auth_context.tenant.id,
    )

    return ApprovalRequestRead.model_validate(approval)




@router.get(
    "/approvals/{approval_request_id}/refund-review",
    response_model=RefundApprovalReviewRead,
)
async def get_refund_approval_review(
    approval_request_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> RefundApprovalReviewRead:
    return await AgentRunService(
        session
    ).get_refund_approval_review(
        approval_request_id,
        tenant_id=auth_context.tenant.id,
    )


@router.get(
    "/approvals/{approval_request_id}/payment-issue-review",
    response_model=PaymentIssueApprovalReviewRead,
)
async def get_payment_issue_approval_review(
    approval_request_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> PaymentIssueApprovalReviewRead:
    return await AgentRunService(
        session
    ).get_payment_issue_approval_review(
        approval_request_id,
        tenant_id=auth_context.tenant.id,
    )


@router.get(
    "/approvals/{approval_request_id}/escalation-review",
    response_model=EscalationApprovalReviewRead,
)
async def get_escalation_approval_review(
    approval_request_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> EscalationApprovalReviewRead:
    return await AgentRunService(
        session
    ).get_escalation_approval_review(
        approval_request_id,
        tenant_id=auth_context.tenant.id,
    )


@router.get(
    "/approvals/{approval_request_id}/return-replacement-review",
    response_model=ReturnReplacementApprovalReviewRead,
)
async def get_return_replacement_approval_review(
    approval_request_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> ReturnReplacementApprovalReviewRead:
    return await AgentRunService(
        session
    ).get_return_replacement_approval_review(
        approval_request_id,
        tenant_id=auth_context.tenant.id,
    )


@router.get(
    "/approvals/{approval_request_id}/cancellation-review",
    response_model=CancellationApprovalReviewRead,
)
async def get_cancellation_approval_review(
    approval_request_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> CancellationApprovalReviewRead:
    return await AgentRunService(
        session
    ).get_cancellation_approval_review(
        approval_request_id,
        tenant_id=auth_context.tenant.id,
    )


@router.post(
    "/approvals/{approval_request_id}/approve",
    response_model=ApprovalDecisionResponse,
)
async def approve_request(
    approval_request_id: uuid.UUID,
    payload: ApprovalDecisionRequest,
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
) -> ApprovalDecisionResponse:
    result = await ApprovalService(session).approve(
        approval_request_id=approval_request_id,
        reviewer_id=auth_context.user.id,
        reviewer_notes=payload.reviewer_notes,
        tenant_id=auth_context.tenant.id,
    )

    return ApprovalDecisionResponse(
        approval=ApprovalRequestRead.model_validate(
            result.approval,
        ),
        agent_run=AgentRunRead.model_validate(
            result.agent_run,
        ),
        message_id=(
            result.message.id
            if result.message is not None
            else None
        ),
    )


@router.post(
    "/approvals/{approval_request_id}/reject",
    response_model=ApprovalDecisionResponse,
)
async def reject_request(
    approval_request_id: uuid.UUID,
    payload: ApprovalDecisionRequest,
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
) -> ApprovalDecisionResponse:
    result = await ApprovalService(session).reject(
        approval_request_id=approval_request_id,
        reviewer_id=auth_context.user.id,
        reviewer_notes=payload.reviewer_notes,
        tenant_id=auth_context.tenant.id,
    )

    return ApprovalDecisionResponse(
        approval=ApprovalRequestRead.model_validate(
            result.approval,
        ),
        agent_run=AgentRunRead.model_validate(
            result.agent_run,
        ),
        message_id=None,
    )
