#!/usr/bin/env python3
import argparse
import asyncio
import os

from sqlalchemy.ext.asyncio import create_async_engine

from app.channel_provisioning import (
    TECHY_FELLOW_ADMIN_ID,
    TECHY_FELLOW_TENANT_ID,
    WhatsAppChannelProvisioningRequest,
    provision_whatsapp_channel,
)
from app.core.config import get_settings


async def run(arguments: argparse.Namespace) -> None:
    if not arguments.authorize_whatsapp_channel_mapping:
        raise SystemExit("Explicit --authorize-whatsapp-channel-mapping is required")
    settings = get_settings()
    request = WhatsAppChannelProvisioningRequest(
        tenant_id=TECHY_FELLOW_TENANT_ID,
        administrator_user_id=TECHY_FELLOW_ADMIN_ID,
        phone_number_id=settings.whatsapp_phone_number_id or "",
        business_account_id=settings.whatsapp_business_account_id or "",
        operator_reference=os.environ.get("TECHYHR_PROVISIONING_OPERATOR", ""),
        environment=settings.environment,
        authorized=arguments.authorize_whatsapp_channel_mapping,
    )
    engine = create_async_engine(settings.migration_database_url, pool_pre_ping=True)
    try:
        async with engine.begin() as connection:
            result = await provision_whatsapp_channel(connection, request)
    finally:
        await engine.dispose()
    print("status=completed organization=techy-fellow-limited channel=whatsapp")
    print(f"mapping_created={str(result.created).lower()}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Map the configured WhatsApp account to Techy Fellow Limited"
    )
    parser.add_argument("--authorize-whatsapp-channel-mapping", action="store_true")
    asyncio.run(run(parser.parse_args()))


if __name__ == "__main__":
    main()
