from dataclasses import dataclass
from pathlib import Path

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.user import User, UserAuthProvider
from app.repositories.user import UserRepository


class FirebaseIdentityError(Exception):
    """Raised when a Firebase identity cannot authenticate SupportOps."""


class FirebaseConfigurationError(FirebaseIdentityError):
    """Raised when Firebase Admin is not configured for token verification."""


class FirebaseTokenError(FirebaseIdentityError):
    """Raised when Firebase ID token verification fails."""


class FirebaseUserLinkError(FirebaseIdentityError):
    """Raised when Firebase identity cannot be safely linked to a user."""


@dataclass(frozen=True)
class VerifiedFirebaseToken:
    uid: str
    email: str | None
    email_verified: bool


class FirebaseTokenVerifier:
    """Firebase Admin SDK adapter.

    Firebase is identity-only in SupportOps. This verifier returns Firebase UID
    and email facts only; tenant, role, and permissions are resolved later from
    PostgreSQL.
    """

    def __init__(self) -> None:
        self._initialized = False

    def _ensure_initialized(self) -> None:
        if self._initialized:
            return

        if not settings.firebase_project_id:
            raise FirebaseConfigurationError(
                "Firebase authentication is not configured.",
            )

        try:
            import firebase_admin
            from firebase_admin import credentials
        except ModuleNotFoundError as exc:
            raise FirebaseConfigurationError(
                "Firebase Admin SDK is not installed.",
            ) from exc

        if firebase_admin._apps:
            self._initialized = True
            return

        options = {
            "projectId": settings.firebase_project_id,
        }
        if settings.firebase_credentials_path:
            credential_path = Path(settings.firebase_credentials_path)
            credential = credentials.Certificate(str(credential_path))
            firebase_admin.initialize_app(credential, options)
        else:
            firebase_admin.initialize_app(options=options)

        self._initialized = True

    def verify(self, token: str) -> VerifiedFirebaseToken:
        self._ensure_initialized()

        try:
            from firebase_admin import auth

            decoded = auth.verify_id_token(
                token,
                check_revoked=settings.firebase_check_revoked,
            )
        except Exception as exc:
            raise FirebaseTokenError(
                "Firebase authentication token is invalid.",
            ) from exc

        uid = decoded.get("uid") or decoded.get("sub")
        if not isinstance(uid, str) or not uid.strip():
            raise FirebaseTokenError(
                "Firebase authentication token is invalid.",
            )

        email = decoded.get("email")
        email_verified = decoded.get("email_verified") is True

        return VerifiedFirebaseToken(
            uid=uid,
            email=email if isinstance(email, str) else None,
            email_verified=email_verified,
        )


firebase_token_verifier = FirebaseTokenVerifier()


class FirebaseIdentityService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repository = UserRepository(session)

    async def authenticate_token(
        self,
        token: str,
    ) -> User:
        verified = firebase_token_verifier.verify(token)

        user = await self.repository.get_by_firebase_uid(verified.uid)
        if user is not None:
            return self._ensure_active(user)

        user = await self._link_by_verified_email(verified)
        return self._ensure_active(user)

    async def _link_by_verified_email(
        self,
        verified: VerifiedFirebaseToken,
    ) -> User:
        if not verified.email_verified or not verified.email:
            raise FirebaseUserLinkError(
                "Firebase identity is not linked to a SupportOps user.",
            )

        user = await self.repository.get_by_email(verified.email)
        if user is None:
            raise FirebaseUserLinkError(
                "Firebase identity is not linked to a SupportOps user.",
            )

        if user.firebase_uid is not None:
            raise FirebaseUserLinkError(
                "SupportOps user is already linked to another Firebase identity.",
            )

        user.firebase_uid = verified.uid
        user.auth_provider = UserAuthProvider.FIREBASE

        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise FirebaseUserLinkError(
                "Firebase identity could not be linked safely.",
            ) from exc

        await self.session.refresh(user)
        return user

    @staticmethod
    def _ensure_active(user: User) -> User:
        if not user.is_active:
            raise FirebaseUserLinkError(
                "Authenticated user account is inactive.",
            )
        return user
