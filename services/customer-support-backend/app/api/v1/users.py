import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authorization import (
    authorization_exception,
)
from app.core.database import get_db_session
from app.core.exceptions import BusinessRuleError
from app.core.tenant_context import (
    TenantAdministratorContext,
    TenantSupervisorContext,
    tenant_authorization_exception,
)
from app.models.tenant import LEGACY_TENANT_ID
from app.schemas.user import UserCreate, UserRead, UserUpdate
from app.services.user import UserService, ensure_user_create_allowed


router = APIRouter(
    prefix="/users",
    tags=["Users"],
)

DatabaseSession = Annotated[
    AsyncSession,
    Depends(get_db_session),
]


def _require_legacy_user_api(tenant_id: uuid.UUID) -> None:
    """Keep password-based global-user administration compatibility-only.

    New tenant staff must be provisioned through tenant-scoped invitations.
    This endpoint remains available only for the legacy workspace while older
    local tooling and migration tests are retired.
    """
    if tenant_id != LEGACY_TENANT_ID:
        raise tenant_authorization_exception(
            "Direct user provisioning is available only in the legacy "
            "compatibility workspace. Use staff invitations for tenant users."
        )


@router.post(
    "",
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_user(
    payload: UserCreate,
    session: DatabaseSession,
    auth_context: TenantSupervisorContext,
) -> UserRead:
    _require_legacy_user_api(auth_context.tenant.id)
    try:
        ensure_user_create_allowed(
            actor_role=auth_context.role,
            requested_role=payload.role,
        )
    except BusinessRuleError as exc:
        raise authorization_exception(str(exc)) from exc

    user = await UserService(session).create_user(payload)
    return UserRead.model_validate(user)


@router.get(
    "",
    response_model=list[UserRead],
)
async def list_users(
    session: DatabaseSession,
    auth_context: TenantAdministratorContext,
) -> list[UserRead]:
    _require_legacy_user_api(auth_context.tenant.id)
    users = await UserService(session).list_users(
        tenant_id=auth_context.tenant.id
    )
    return [UserRead.model_validate(user) for user in users]


@router.get(
    "/{user_id}",
    response_model=UserRead,
)
async def get_user(
    user_id: uuid.UUID,
    session: DatabaseSession,
    auth_context: TenantAdministratorContext,
) -> UserRead:
    _require_legacy_user_api(auth_context.tenant.id)
    user = await UserService(session).get_user(
        user_id,
        tenant_id=auth_context.tenant.id,
    )
    return UserRead.model_validate(user)


@router.patch(
    "/{user_id}",
    response_model=UserRead,
)
async def update_user(
    user_id: uuid.UUID,
    payload: UserUpdate,
    session: DatabaseSession,
    auth_context: TenantAdministratorContext,
) -> UserRead:
    _require_legacy_user_api(auth_context.tenant.id)
    if user_id == auth_context.user.id and payload.is_active is False:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Administrators cannot deactivate their own account.",
        )

    user = await UserService(session).update_user(
        user_id,
        payload,
        tenant_id=auth_context.tenant.id,
    )
    return UserRead.model_validate(user)
