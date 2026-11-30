"""Create the first administrator account outside the HTTP API."""

from __future__ import annotations

import asyncio
import getpass
import os
import sys

from app.core.database import AsyncSessionLocal, engine
from app.core.exceptions import ResourceConflictError
from app.models.user import UserRole
from app.schemas.user import UserCreate
from app.services.user import UserService


def _read_required(name: str, *, secret: bool = False) -> str:
    value = os.getenv(name)
    if value:
        return value
    if not sys.stdin.isatty():
        raise RuntimeError(f"{name} is required in non-interactive mode.")
    prompt = f"{name}: "
    return getpass.getpass(prompt) if secret else input(prompt)


async def main() -> None:
    email = _read_required("SUPPORTOPS_BOOTSTRAP_ADMIN_EMAIL")
    password = _read_required(
        "SUPPORTOPS_BOOTSTRAP_ADMIN_PASSWORD",
        secret=True,
    )
    full_name = os.getenv(
        "SUPPORTOPS_BOOTSTRAP_ADMIN_NAME",
        "Bootstrap Administrator",
    )

    async with AsyncSessionLocal() as session:
        service = UserService(session)
        if await service.repository.exists_with_role(UserRole.ADMINISTRATOR):
            raise RuntimeError("Administrator bootstrap already exists.")

        existing = await service.repository.get_by_email(email)
        if existing is not None:
            raise RuntimeError("A non-administrator user already uses this email.")

        try:
            user = await service.create_user(
                UserCreate(
                    email=email,
                    password=password,
                    full_name=full_name,
                    role=UserRole.ADMINISTRATOR,
                )
            )
        except ResourceConflictError as exc:
            raise RuntimeError("Administrator bootstrap already exists.") from exc

    await engine.dispose()
    print(f"Created administrator account for {user.email}.")


if __name__ == "__main__":
    asyncio.run(main())
