#!/usr/bin/env python3
import argparse
import asyncio
import getpass
from urllib.parse import urlparse

import httpx

from app.auth.pkce import browser_authorization_code
from app.channel_provisioning import TECHY_FELLOW_TENANT_ID
from app.core.config import get_settings


def loopback_api_url(value: str) -> str:
    parsed = urlparse(value)
    if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost"}:
        raise argparse.ArgumentTypeError("API URL must be loopback HTTP")
    return value.rstrip("/")


async def run(arguments: argparse.Namespace) -> None:
    if not arguments.authorize_conversation_creation:
        raise SystemExit("Explicit --authorize-conversation-creation is required")
    if not arguments.confirm_allowlisted_opted_in_test_recipient:
        raise SystemExit("Allowlisted opted-in test recipient confirmation is required")
    recipient = getpass.getpass("Verified WhatsApp test recipient (hidden, digits only): ")
    settings = get_settings()
    access_token = await browser_authorization_code(settings)
    url = (
        f"{arguments.api_url}/api/v1/tenants/{TECHY_FELLOW_TENANT_ID}"
        "/messaging/conversations/initiate-whatsapp-test"
    )
    async with httpx.AsyncClient(timeout=10, follow_redirects=False) as client:
        response = await client.post(
            url,
            json={
                "recipient": recipient,
                "confirmed_allowlisted_opted_in_test_recipient": True,
            },
            headers={"Authorization": f"Bearer {access_token}"},
        )
    if response.status_code != 200:
        raise SystemExit(f"Conversation initiation failed with HTTP {response.status_code}")
    result = response.json()
    print("status=conversation_ready")
    print(f"conversation_id={result['conversation_id']}")
    print(f"created={str(bool(result['created'])).lower()}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Create or reuse one authorized WhatsApp test conversation"
    )
    parser.add_argument("--authorize-conversation-creation", action="store_true")
    parser.add_argument(
        "--confirm-allowlisted-opted-in-test-recipient", action="store_true"
    )
    parser.add_argument(
        "--api-url", type=loopback_api_url, default="http://127.0.0.1:8000"
    )
    asyncio.run(run(parser.parse_args()))


if __name__ == "__main__":
    main()
