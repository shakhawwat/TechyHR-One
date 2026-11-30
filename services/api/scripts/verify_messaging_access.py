#!/usr/bin/env python3
import argparse
import asyncio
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
    settings = get_settings()
    access_token = await browser_authorization_code(settings)
    url = (
        f"{arguments.api_url}/api/v1/tenants/{TECHY_FELLOW_TENANT_ID}"
        "/messaging/conversations"
    )
    async with httpx.AsyncClient(timeout=10, follow_redirects=False) as client:
        response = await client.get(url, headers={"Authorization": f"Bearer {access_token}"})
    if response.status_code != 200:
        raise SystemExit(f"Messaging access verification failed with HTTP {response.status_code}")
    conversations = response.json()
    if not isinstance(conversations, list):
        raise SystemExit("Messaging API returned an invalid response")
    print("status=authenticated role=tenant_admin")
    print(f"conversation_count={len(conversations)}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Verify Keycloak-authenticated TechyHR messaging access"
    )
    parser.add_argument(
        "--api-url", type=loopback_api_url, default="http://127.0.0.1:8000"
    )
    asyncio.run(run(parser.parse_args()))


if __name__ == "__main__":
    main()
