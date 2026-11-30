from fastapi import (
    APIRouter,
    Request,
    status,
)

from app.core.authorization import AuthenticatedUser
from app.core.dependencies import DatabaseSession
from app.core.tenant_context import (
    TenantAuthContext,
    tenant_authorization_exception,
)
from app.models.tenant import TenantMembershipRole
from app.schemas.workspace_onboarding import (
    CompanyProfileUpdate,
    CompanyProfileUpdateResponse,
    WorkspaceCreate,
    WorkspaceCreateResponse,
    WorkspaceLaunchResponse,
    WorkspaceOnboardingRead,
)
from app.schemas.commercial import (
    EntitlementRead,
    SubscriptionRead,
    WorkspaceAIConfigurationRead,
    WorkspaceAIConfigurationUpdate,
)
from app.services.ai_configuration import AIConfigurationService
from app.services.entitlements import EntitlementService
from app.services.subscription import SubscriptionService
from app.services.workspace_onboarding import (
    WorkspaceOnboardingService,
)


router = APIRouter(
    tags=[
        "workspace-onboarding",
    ],
)


@router.post(
    "/workspaces",
    response_model=WorkspaceCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_workspace(
    payload: WorkspaceCreate,
    request: Request,
    current_user: AuthenticatedUser,
    session: DatabaseSession,
) -> WorkspaceCreateResponse:
    if (
        getattr(
            request.state,
            "auth_scope",
            "staff",
        )
        == "customer_portal"
    ):
        raise tenant_authorization_exception(
            "Customer portal tokens cannot create staff workspaces.",
        )

    return await WorkspaceOnboardingService(
        session
    ).create_workspace(
        creator=current_user,
        payload=payload,
    )


@router.get(
    "/onboarding",
    response_model=WorkspaceOnboardingRead,
)
async def get_workspace_onboarding(
    auth_context: TenantAuthContext,
    session: DatabaseSession,
) -> WorkspaceOnboardingRead:
    return await WorkspaceOnboardingService(
        session
    ).get_onboarding(
        tenant=auth_context.tenant,
        membership=auth_context.membership,
    )


@router.post(
    "/onboarding/launch",
    response_model=WorkspaceLaunchResponse,
)
async def launch_workspace(
    auth_context: TenantAuthContext,
    session: DatabaseSession,
) -> WorkspaceLaunchResponse:
    if (
        auth_context.membership.role
        != TenantMembershipRole.ADMINISTRATOR
        or not auth_context.membership.is_active
    ):
        raise tenant_authorization_exception(
            "Administrator access is required to launch a workspace.",
        )

    return await WorkspaceOnboardingService(
        session
    ).launch_workspace(
        tenant=auth_context.tenant,
        membership=auth_context.membership,
    )


@router.get(
    "/subscription",
    response_model=SubscriptionRead,
)
async def get_subscription(
    auth_context: TenantAuthContext,
    session: DatabaseSession,
) -> SubscriptionRead:
    subscription = await SubscriptionService(
        session
    ).ensure_business_trial(
        tenant_id=auth_context.tenant.id,
    )
    await session.commit()
    await session.refresh(subscription)
    return SubscriptionService.to_read(subscription)


@router.get(
    "/entitlements",
    response_model=EntitlementRead,
)
async def get_entitlements(
    auth_context: TenantAuthContext,
    session: DatabaseSession,
) -> EntitlementRead:
    subscription = await SubscriptionService(
        session
    ).ensure_business_trial(
        tenant_id=auth_context.tenant.id,
    )
    await session.commit()
    await session.refresh(subscription)
    return EntitlementService.resolve(subscription)


@router.get(
    "/workspace/ai-configuration",
    response_model=WorkspaceAIConfigurationRead,
)
async def get_workspace_ai_configuration(
    auth_context: TenantAuthContext,
) -> WorkspaceAIConfigurationRead:
    return AIConfigurationService.workspace_read(
        auth_context.tenant
    )


@router.patch(
    "/workspace/ai-configuration",
    response_model=WorkspaceAIConfigurationRead,
)
async def update_workspace_ai_configuration(
    payload: WorkspaceAIConfigurationUpdate,
    auth_context: TenantAuthContext,
    session: DatabaseSession,
) -> WorkspaceAIConfigurationRead:
    if (
        auth_context.membership.role
        != TenantMembershipRole.ADMINISTRATOR
        or not auth_context.membership.is_active
    ):
        raise tenant_authorization_exception(
            "Administrator access is required to update workspace AI configuration.",
        )

    return await AIConfigurationService(
        session
    ).update_workspace_ai(
        tenant=auth_context.tenant,
        ai_enabled=payload.ai_enabled,
    )


@router.put(
    "/onboarding/company",
    response_model=CompanyProfileUpdateResponse,
)
async def update_company_profile(
    payload: CompanyProfileUpdate,
    auth_context: TenantAuthContext,
    session: DatabaseSession,
) -> CompanyProfileUpdateResponse:
    if (
        auth_context.membership.role
        != TenantMembershipRole.ADMINISTRATOR
        or not auth_context.membership.is_active
    ):
        raise tenant_authorization_exception(
            "Administrator access is required to update company onboarding.",
        )

    return await WorkspaceOnboardingService(
        session
    ).update_company_profile(
        tenant=auth_context.tenant,
        membership=auth_context.membership,
        payload=payload,
    )
