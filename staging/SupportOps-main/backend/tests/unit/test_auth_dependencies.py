from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core import dependencies
from app.core.security import TokenDecodeError


@pytest.mark.asyncio
async def test_resolve_identity_token_falls_back_to_firebase(monkeypatch) -> None:
    session = MagicMock()
    expected_user = MagicMock()

    def reject_as_legacy_jwt(token: str):
        raise TokenDecodeError("not a SupportOps JWT")

    authenticate_token = AsyncMock(return_value=expected_user)

    monkeypatch.setattr(dependencies, "decode_access_token", reject_as_legacy_jwt)
    monkeypatch.setattr(
        dependencies.FirebaseIdentityService,
        "authenticate_token",
        authenticate_token,
    )

    resolved = await dependencies.resolve_identity_token(
        session=session,
        token="firebase-id-token",
    )

    assert resolved is expected_user
    authenticate_token.assert_awaited_once_with("firebase-id-token")


@pytest.mark.asyncio
async def test_optional_user_accepts_firebase_identity(monkeypatch) -> None:
    session = MagicMock()
    expected_user = MagicMock()
    resolve = AsyncMock(return_value=expected_user)

    monkeypatch.setattr(dependencies, "resolve_identity_token", resolve)

    resolved = await dependencies.get_optional_user(
        session=session,
        token="firebase-id-token",
    )

    assert resolved is expected_user
    resolve.assert_awaited_once_with(
        session=session,
        token="firebase-id-token",
    )


@pytest.mark.asyncio
async def test_optional_user_returns_none_without_token() -> None:
    session = MagicMock()

    resolved = await dependencies.get_optional_user(
        session=session,
        token=None,
    )

    assert resolved is None


@pytest.mark.asyncio
async def test_optional_user_fails_soft_for_invalid_token(monkeypatch) -> None:
    session = MagicMock()
    resolve = AsyncMock(
        side_effect=dependencies.IdentityResolutionError("invalid token")
    )

    monkeypatch.setattr(dependencies, "resolve_identity_token", resolve)

    resolved = await dependencies.get_optional_user(
        session=session,
        token="invalid-token",
    )

    assert resolved is None
