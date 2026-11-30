from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status

from app.core.dependencies import CurrentUser, DatabaseSession
from app.models.platform_access import PlatformAccess, PlatformAccessRole
from app.models.user import User
from app.repositories.platform_access import PlatformAccessRepository


@dataclass(frozen=True)
class PlatformAuthContext:
    user: User
    access: PlatformAccess
    role: PlatformAccessRole


def platform_authorization_exception() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Platform administrator access is required.",
    )


async def require_platform_admin(
    request: Request,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> PlatformAuthContext:
    access = await PlatformAccessRepository(session).get_by_user_id(
        current_user.id,
    )
    if (
        access is None
        or not access.is_active
        or access.role != PlatformAccessRole.PLATFORM_ADMIN
    ):
        raise platform_authorization_exception()

    context = PlatformAuthContext(
        user=current_user,
        access=access,
        role=access.role,
    )
    request.state.platform_auth_context = context
    return context


PlatformAdminContext = Annotated[
    PlatformAuthContext,
    Depends(require_platform_admin),
]
