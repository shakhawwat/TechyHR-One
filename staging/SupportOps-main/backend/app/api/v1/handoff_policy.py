from fastapi import APIRouter

from app.core.dependencies import DatabaseSession
from app.core.tenant_context import (
    TenantAdministratorContext,
    TenantStaffContext,
)
from app.schemas.ai_control import HandoffPolicyRead, HandoffPolicyUpdate
from app.services.ai_configuration import AIConfigurationService


router = APIRouter(
    prefix="/handoff-policy",
    tags=["Human Handoff"],
)


@router.get(
    "",
    response_model=HandoffPolicyRead,
)
async def get_handoff_policy(
    session: DatabaseSession,
    auth_context: TenantStaffContext,
) -> HandoffPolicyRead:
    return await AIConfigurationService(
        session,
    ).get_handoff_policy(
        tenant_id=auth_context.tenant.id,
    )


@router.patch(
    "",
    response_model=HandoffPolicyRead,
)
async def update_handoff_policy(
    payload: HandoffPolicyUpdate,
    session: DatabaseSession,
    auth_context: TenantAdministratorContext,
) -> HandoffPolicyRead:
    return await AIConfigurationService(
        session,
    ).update_handoff_policy(
        tenant_id=auth_context.tenant.id,
        payload=payload,
    )
