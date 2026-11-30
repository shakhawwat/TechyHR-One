import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from jwt import ExpiredSignatureError, InvalidTokenError
from pwdlib import PasswordHash

from app.core.config import settings


password_hash = PasswordHash.recommended()


class TokenDecodeError(Exception):
    """Raised when a JWT cannot be safely decoded."""


class TokenExpiredError(TokenDecodeError):
    """Raised when a JWT has expired."""


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(
    plain_password: str,
    hashed_password: str,
) -> bool:
    return password_hash.verify(
        plain_password,
        hashed_password,
    )


def create_access_token(
    *,
    user_id: uuid.UUID,
    role: str,
    auth_scope: str = "staff",
    additional_claims: dict[str, Any] | None = None,
    expires_delta: timedelta | None = None,
) -> tuple[str, int]:
    now = datetime.now(timezone.utc)

    lifetime = expires_delta or timedelta(
        minutes=settings.jwt_access_token_expire_minutes,
    )

    expires_at = now + lifetime

    payload: dict[str, Any] = {
        "sub": str(user_id),
        "role": role,
        "type": "access",
        "auth_scope": auth_scope,
        "iat": now,
        "exp": expires_at,
        "jti": str(uuid.uuid4()),
    }
    if additional_claims:
        payload.update(additional_claims)

    token = jwt.encode(
        payload,
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )

    expires_in = int(lifetime.total_seconds())

    return token, expires_in


def decode_access_token(token: str) -> dict[str, Any]:
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            options={
                "require": [
                    "sub",
                    "type",
                    "iat",
                    "exp",
                    "jti",
                ],
            },
        )
    except ExpiredSignatureError as exc:
        raise TokenExpiredError(
            "Authentication token has expired.",
        ) from exc
    except InvalidTokenError as exc:
        raise TokenDecodeError(
            "Authentication token is invalid.",
        ) from exc

    if payload.get("type") != "access":
        raise TokenDecodeError(
            "Authentication token has an invalid type.",
        )

    return payload
