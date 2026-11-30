#!/usr/bin/env python3
import argparse
import asyncio
from urllib.parse import urlparse
from uuid import NAMESPACE_URL, UUID, uuid5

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
    if not arguments.authorize_live_whatsapp_template:
        raise SystemExit("Explicit --authorize-live-whatsapp-template is required")
    if settings.environment == "production" or not settings.whatsapp_messaging_enabled:
        raise SystemExit("Authorized development WhatsApp live sending is not enabled")
    access_token = await browser_authorization_code(settings)
    url = (
        f"{arguments.api_url}/api/v1/tenants/{TECHY_FELLOW_TENANT_ID}/messaging/"
        f"conversations/{arguments.conversation_id}/messages"
    )
    payload = {
        "client_message_id": "approved-template-" + str(uuid5(
            NAMESPACE_URL,
            f"techyhr:{arguments.conversation_id}:{arguments.template_name}:"
            f"{arguments.template_language}",
        )),
        "message_type": "template",
        "template_name": arguments.template_name,
        "template_language": arguments.template_language,
    }
    async with httpx.AsyncClient(timeout=15, follow_redirects=False) as client:
        response = await client.post(
            url,
            json=payload,
            headers={"Authorization": f"Bearer {access_token}"},
        )
    if response.status_code != 201:
        try:
            failure = response.json()
        except ValueError:
            failure = {}
        for field in (
            "category", "provider_status", "provider_code", "provider_subcode",
            "response_received", "message_acceptance", "delivery_status",
        ):
            if field in failure:
                print(f"{field}={failure[field]}")
        raise SystemExit(f"Template test failed with HTTP {response.status_code}")
    print("status=template_sent")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Send one explicitly authorized WhatsApp template through TechyHR"
    )
    parser.add_argument("conversation_id", type=UUID)
    parser.add_argument("template_name")
    parser.add_argument("template_language")
    parser.add_argument("--authorize-live-whatsapp-template", action="store_true")
    parser.add_argument(
        "--api-url", type=loopback_api_url, default="http://127.0.0.1:8000"
    )
    asyncio.run(run(parser.parse_args()))


if __name__ == "__main__":
    main()
