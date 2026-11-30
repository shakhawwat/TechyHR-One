#!/usr/bin/env python3
import argparse
import asyncio
import os

from sqlalchemy.ext.asyncio import create_async_engine

from app.auth.oidc import OIDCUserInfoVerifier
from app.auth.pkce import browser_authorization_code
from app.core.config import get_settings
from app.provisioning import DevelopmentProvisioningRequest, provision_development_tenant


async def run(arguments: argparse.Namespace) -> None:
    settings = get_settings()
    operator_reference = os.environ.get("TECHYHR_PROVISIONING_OPERATOR", "")
    if not arguments.authorize_development_provisioning:
        raise SystemExit("Explicit --authorize-development-provisioning is required")
    access_token = await browser_authorization_code(settings)
    identity = await OIDCUserInfoVerifier(settings).verify_access_token(access_token)
    request = DevelopmentProvisioningRequest(
        administrator_identity=identity,
        operator_reference=operator_reference,
        environment=settings.environment,
        authorized=arguments.authorize_development_provisioning,
    )
    engine = create_async_engine(settings.migration_database_url, pool_pre_ping=True)
    try:
        async with engine.begin() as connection:
            result = await provision_development_tenant(connection, request)
    finally:
        await engine.dispose()
    print("status=completed organization=techy-fellow-limited")
    print(
        f"tenant_created={str(result.tenant_created).lower()} "
        f"user_created={str(result.user_created).lower()} "
        f"membership_created={str(result.membership_created).lower()}"
    )
    print(f"tenant_id={result.tenant_id} administrator_user_id={result.administrator_user_id}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Provision the approved Techy Fellow Limited development tenant"
    )
    parser.add_argument("--authorize-development-provisioning", action="store_true")
    asyncio.run(run(parser.parse_args()))


if __name__ == "__main__":
    main()
