import uuid
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db_session
from app.core.security import (
    TokenDecodeError,
    TokenExpiredError,
    decode_access_token,
)
from app.models.user import User
from app.repositories.user import UserRepository
from app.services.firebase_identity import (
    FirebaseIdentityError,
    FirebaseIdentityService,
)


oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl="/auth/login",
)
optional_oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl="/auth/login",
    auto_error=False,
)

DatabaseSession = Annotated[
    AsyncSession,
    Depends(get_db_session),
]

BearerToken = Annotated[
    str,
    Depends(oauth2_scheme),
]


class IdentityResolutionError(Exception):
    """Raised when a bearer token cannot resolve to an active SupportOps user."""


@dataclass(frozen=True)
class ResolvedIdentity:
    user: User
    auth_scope: str
    claims: dict


def authentication_exception(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={
            "WWW-Authenticate": "Bearer",
        },
    )


async def resolve_identity_context(
    *,
    session: AsyncSession,
    token: str,
) -> ResolvedIdentity:
    """Resolve either a legacy SupportOps JWT or a Firebase ID token.

    Firebase remains identity-only. Once a Firebase token is verified, the
    FirebaseIdentityService resolves or safely links it to the authoritative
    SupportOps user stored in PostgreSQL. Tenant roles and permissions continue
    to be resolved from tenant memberships elsewhere.
    """

    try:
        payload = decode_access_token(token)
    except TokenExpiredError as exc:
        # An expired SupportOps JWT must fail closed rather than being retried as
        # a Firebase token.
        raise IdentityResolutionError(str(exc)) from exc
    except TokenDecodeError:
        try:
            from app.services.keycloak_identity import (
                KeycloakIdentityError,
                KeycloakIdentityService,
            )
            kc_user, kc_claims = await KeycloakIdentityService(session).authenticate_token(token)
            return ResolvedIdentity(
                user=kc_user,
                auth_scope="keycloak",
                claims=kc_claims,
            )
        except Exception:
            pass

        try:
            return ResolvedIdentity(
                user=await FirebaseIdentityService(session).authenticate_token(token),
                auth_scope="firebase",
                claims={},
            )
        except FirebaseIdentityError as exc:
            raise IdentityResolutionError("Authentication token is invalid.") from exc

    subject = payload.get("sub")
    try:
        user_id = uuid.UUID(str(subject))
    except (TypeError, ValueError) as exc:
        raise IdentityResolutionError(
            "Authentication token subject is invalid."
        ) from exc

    user = await UserRepository(session).get_by_id(user_id)
    if user is None:
        raise IdentityResolutionError("Authenticated user no longer exists.")
    if not user.is_active:
        raise IdentityResolutionError("Authenticated user account is inactive.")

    return ResolvedIdentity(
        user=user,
        auth_scope=str(payload.get("auth_scope") or "staff"),
        claims=payload,
    )


async def resolve_identity_token(
    *,
    session: AsyncSession,
    token: str,
) -> User:
    return (
        await resolve_identity_context(
            session=session,
            token=token,
        )
    ).user


async def get_current_user(
    request: Request,
    token: BearerToken,
    session: DatabaseSession,
) -> User:
    try:
        resolved = await resolve_identity_context(session=session, token=token)
    except IdentityResolutionError as exc:
        raise authentication_exception(str(exc)) from exc

    user = resolved.user
    request.state.auth_scope = resolved.auth_scope
    request.state.auth_claims = resolved.claims
    request.state.authenticated_user = user
    return user


CurrentUser = Annotated[
    User,
    Depends(get_current_user),
]


async def get_optional_user(
    session: DatabaseSession,
    token: str | None = Depends(optional_oauth2_scheme),
) -> User | None:
    if not token:
        return None

    try:
        return await resolve_identity_token(session=session, token=token)
    except IdentityResolutionError:
        return None


OptionalUser = Annotated[
    User | None,
    Depends(get_optional_user),
]
