"""Grant platform_admin to an existing SupportOps user.

This is an explicit local/bootstrap operation. It never creates users, never
uses email-domain inference, and never reads Firebase claims for authorization.
"""

from __future__ import annotations

import asyncio
import os
import sys

from app.core.database import AsyncSessionLocal, engine
from app.repositories.platform_access import PlatformAccessRepository
from app.repositories.user import UserRepository


def _read_required(name: str) -> str:
    value = os.getenv(name)
    if value:
        return value
    if not sys.stdin.isatty():
        raise RuntimeError(f"{name} is required in non-interactive mode.")
    return input(f"{name}: ")


async def main() -> None:
    email = _read_required("SUPPORTOPS_PLATFORM_ADMIN_EMAIL").strip().lower()
    reason = os.getenv("SUPPORTOPS_PLATFORM_ADMIN_REASON", "manual bootstrap")

    async with AsyncSessionLocal() as session:
        user = await UserRepository(session).get_by_email(email)
        if user is None:
            raise RuntimeError("Existing SupportOps user not found.")

        access = await PlatformAccessRepository(session).grant_platform_admin(
            user_id=user.id,
            granted_reason=reason,
        )
        await session.commit()

    await engine.dispose()
    print(f"Granted {access.role.value} to existing user {email}.")


if __name__ == "__main__":
    asyncio.run(main())
