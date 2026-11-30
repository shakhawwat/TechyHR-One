from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db_session
from app.models.tenant import LEGACY_TENANT_ID, Tenant, TenantStatus
from app.repositories.tenant import TenantRepository
from app.schemas.support import (
    SupportIntakeEvaluateRead,
    SupportIntakeEvaluateRequest,
    SupportRequestCreate,
    SupportRequestRead,
)
from app.services.support_request import SupportRequestService


router = APIRouter(
    prefix="/support",
    tags=["Support Intake"],
)

DatabaseSession = Annotated[
    AsyncSession,
    Depends(get_db_session),
]


async def resolve_public_workspace(
    workspace_slug: str,
    session: DatabaseSession,
) -> Tenant:
    tenant = await TenantRepository(session).get_by_slug(workspace_slug)
    if tenant is None:
        raise HTTPException(status_code=404, detail="Workspace not found.")
    if tenant.status != TenantStatus.ACTIVE:
        raise HTTPException(status_code=404, detail="Workspace not found.")
    return tenant


@router.post(
    "/intake/evaluate",
    response_model=SupportIntakeEvaluateRead,
)
async def evaluate_support_intake(
    payload: SupportIntakeEvaluateRequest,
    session: DatabaseSession,
) -> SupportIntakeEvaluateRead:
    return await SupportRequestService(session).evaluate_intake(
        payload,
        tenant_id=LEGACY_TENANT_ID,
    )


@router.post(
    "/workspaces/{workspace_slug}/intake/evaluate",
    response_model=SupportIntakeEvaluateRead,
)
async def evaluate_workspace_support_intake(
    workspace_slug: str,
    payload: SupportIntakeEvaluateRequest,
    session: DatabaseSession,
) -> SupportIntakeEvaluateRead:
    tenant = await resolve_public_workspace(workspace_slug, session)
    return await SupportRequestService(session).evaluate_intake(
        payload,
        tenant_id=tenant.id,
    )


@router.post(
    "/requests",
    response_model=SupportRequestRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_support_request(
    payload: SupportRequestCreate,
    session: DatabaseSession,
    idempotency_key: Annotated[
        str | None,
        Header(alias="Idempotency-Key"),
    ] = None,
) -> SupportRequestRead:
    return await SupportRequestService(session).submit_request(
        payload=payload,
        idempotency_key=idempotency_key,
        tenant_id=LEGACY_TENANT_ID,
    )


@router.post(
    "/workspaces/{workspace_slug}/requests",
    response_model=SupportRequestRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_workspace_support_request(
    workspace_slug: str,
    payload: SupportRequestCreate,
    session: DatabaseSession,
    idempotency_key: Annotated[
        str | None,
        Header(alias="Idempotency-Key"),
    ] = None,
) -> SupportRequestRead:
    tenant = await resolve_public_workspace(workspace_slug, session)
    return await SupportRequestService(session).submit_request(
        payload=payload,
        idempotency_key=idempotency_key,
        tenant_id=tenant.id,
    )
