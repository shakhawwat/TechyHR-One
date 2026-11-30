from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
    status,
)
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authorization import AuthenticatedUser
from app.core.dependencies import authentication_exception
from app.core.database import get_db_session
from app.core.permissions import get_role_permissions
from app.core.tenant_context import TenantAuthContext
from app.core.tenant_context import tenant_authorization_exception
from app.models.tenant import TenantMembership, TenantStatus
from app.models.user import UserAuthProvider, UserIdentityKind, UserRole
from app.repositories.user import UserRepository
from app.repositories.tenant_membership import TenantMembershipRepository
from app.schemas.auth import (
    AccessTokenResponse,
    AuthenticatedUserResponse,
    FirebaseOwnerBootstrapRequest,
    TenantContextResponse,
    TenantHandoffResponse,
    TenantMembershipOptionResponse,
    UserPermissionsResponse,
)
from app.schemas.user import UserRead
from app.services.auth import (
    AuthService,
    InactiveUserError,
    InvalidCredentialsError,
)
from app.services.firebase_identity import FirebaseIdentityError, firebase_token_verifier


router = APIRouter(
    prefix="/auth",
    tags=["Authentication"],
)

DatabaseSession = Annotated[
    AsyncSession,
    Depends(get_db_session),
]

LoginForm = Annotated[
    OAuth2PasswordRequestForm,
    Depends(),
]


@router.post(
    "/login",
    response_model=AccessTokenResponse,
)
async def login(
    form: LoginForm,
    session: DatabaseSession,
) -> AccessTokenResponse:
    try:
        token, expires_in = await AuthService(
            session,
        ).create_login_token(
            email=form.username,
            password=form.password,
        )
    except InvalidCredentialsError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={
                "WWW-Authenticate": "Bearer",
            },
        ) from exc
    except InactiveUserError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc

    return AccessTokenResponse(
        access_token=token,
        expires_in=expires_in,
    )


@router.get(
    "/me",
    response_model=AuthenticatedUserResponse,
)
async def get_authenticated_user(
    current_user: AuthenticatedUser,
) -> AuthenticatedUserResponse:
    return AuthenticatedUserResponse(
        user=UserRead.model_validate(current_user),
    )


@router.post(
    "/firebase/bootstrap",
    response_model=AuthenticatedUserResponse,
    status_code=status.HTTP_201_CREATED,
)
async def bootstrap_firebase_owner_identity(
    payload: FirebaseOwnerBootstrapRequest,
    request: Request,
    session: DatabaseSession,
) -> AuthenticatedUserResponse:
    authorization = request.headers.get("authorization", "")
    if not authorization.lower().startswith("bearer "):
        raise authentication_exception("Authentication token is missing.")

    firebase_token = authorization.split(" ", 1)[1].strip()
    if not firebase_token:
        raise authentication_exception("Authentication token is missing.")

    try:
        verified = firebase_token_verifier.verify(firebase_token)
    except FirebaseIdentityError as exc:
        raise authentication_exception("Authentication token is invalid.") from exc

    if not verified.email_verified or not verified.email:
        raise authentication_exception(
            "Verified Firebase email is required before creating a SupportOps account.",
        )

    repository = UserRepository(session)
    user = await repository.get_by_firebase_uid(verified.uid)
    if user is not None:
        if not user.is_active:
            raise authentication_exception("Authenticated user account is inactive.")
        return AuthenticatedUserResponse(user=UserRead.model_validate(user))

    email_user = await repository.get_by_email(verified.email)
    if email_user is not None:
        if email_user.firebase_uid is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="SupportOps user is already linked to another Firebase identity.",
            )
        if not email_user.is_active:
            raise authentication_exception("Authenticated user account is inactive.")
        email_user.firebase_uid = verified.uid
        email_user.auth_provider = UserAuthProvider.FIREBASE
        email_user.password_login_enabled = False
        try:
            await session.commit()
        except IntegrityError as exc:
            await session.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Firebase identity could not be linked safely.",
            ) from exc
        await session.refresh(email_user)
        return AuthenticatedUserResponse(user=UserRead.model_validate(email_user))

    try:
        user = await repository.create(
            email=verified.email,
            hashed_password=None,
            full_name=payload.full_name.strip(),
            role=UserRole.CUSTOMER,
            identity_kind=UserIdentityKind.STAFF,
            auth_provider=UserAuthProvider.FIREBASE,
            password_login_enabled=False,
        )
        user.firebase_uid = verified.uid
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Firebase identity could not be linked safely.",
        ) from exc

    await session.refresh(user)
    return AuthenticatedUserResponse(user=UserRead.model_validate(user))


@router.get(
    "/permissions",
    response_model=UserPermissionsResponse,
)
async def get_authenticated_permissions(
    auth_context: TenantAuthContext,
) -> UserPermissionsResponse:
    return UserPermissionsResponse(
        user_id=str(auth_context.user.id),
        role=UserRole(auth_context.role.value),
        permissions=get_role_permissions(UserRole(auth_context.role.value)),
    )


def _membership_option(
    membership: TenantMembership,
) -> TenantMembershipOptionResponse:
    return TenantMembershipOptionResponse(
        tenant_id=str(membership.tenant.id),
        tenant_slug=membership.tenant.slug,
        tenant_status=membership.tenant.status,
        membership_id=str(membership.id),
        role=membership.role,
        permissions=get_role_permissions(UserRole(membership.role.value)),
    )


@router.get(
    "/tenant-memberships",
    response_model=TenantHandoffResponse,
)
async def list_authenticated_tenant_memberships(
    request: Request,
    current_user: AuthenticatedUser,
    session: DatabaseSession,
) -> TenantHandoffResponse:
    if getattr(request.state, "auth_scope", "staff") == "customer_portal":
        raise tenant_authorization_exception(
            "Customer portal tokens cannot authorize tenant staff operations.",
        )

    memberships = await TenantMembershipRepository(
        session,
    ).list_active_memberships_for_user(current_user.id)
    active_memberships = [
        membership
        for membership in memberships
        if membership.tenant.status == TenantStatus.ACTIVE
    ]
    options = [
        _membership_option(membership)
        for membership in active_memberships
    ]
    default_tenant_id = (
        options[0].tenant_id
        if len(options) == 1
        else None
    )
    return TenantHandoffResponse(
        memberships=options,
        membership_count=len(options),
        default_tenant_id=default_tenant_id,
        requires_selection=len(options) > 1,
        no_workspace=len(options) == 0,
    )


@router.get(
    "/tenant-context",
    response_model=TenantContextResponse,
)
async def get_authenticated_tenant_context(
    auth_context: TenantAuthContext,
) -> TenantContextResponse:
    return TenantContextResponse(
        user_id=str(auth_context.user.id),
        tenant_id=str(auth_context.tenant.id),
        tenant_slug=auth_context.tenant.slug,
        tenant_status=auth_context.tenant.status,
        membership_id=str(auth_context.membership.id),
        role=auth_context.role,
        permissions=get_role_permissions(UserRole(auth_context.role.value)),
    )
