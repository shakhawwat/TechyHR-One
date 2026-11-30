"""Read tenant knowledge through authenticated API access without printing tokens."""
import argparse
import asyncio
import json
from urllib.parse import urlparse

import httpx

from app.auth.pkce import browser_authorization_code
from app.channel_provisioning import TECHY_FELLOW_TENANT_ID
from app.core.config import get_settings


def loopback_url(value: str) -> str:
    parsed = urlparse(value)
    if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost"}:
        raise argparse.ArgumentTypeError("API URL must be loopback HTTP")
    return value.rstrip("/")


async def run(api_url: str, *, approve_documented: bool) -> None:
    settings = get_settings()

    def show_authorization_url(url: str) -> bool:
        print(f"authorization_url={url}", flush=True)
        return True

    token = await browser_authorization_code(settings, browser_open=show_authorization_url)
    url = f"{api_url}/api/v1/tenants/{TECHY_FELLOW_TENANT_ID}/ai/knowledge"
    async with httpx.AsyncClient(timeout=10, follow_redirects=False) as client:
        response = await client.get(url, headers={"Authorization": f"Bearer {token}"})
    if response.status_code != 200:
        raise SystemExit(f"Knowledge review failed with HTTP {response.status_code}")
    records = response.json()
    if not isinstance(records, list):
        raise SystemExit("Knowledge API returned an invalid response")
    print(f"status=authenticated role=tenant_admin knowledge_count={len(records)}")
    print(json.dumps(records, ensure_ascii=False, indent=2))
    if approve_documented:
        approved = 0
        async with httpx.AsyncClient(timeout=10, follow_redirects=False) as approval_client:
            for record in records:
                if (
                    record.get("approval_status") == "draft"
                    and str(record.get("source_reference", "")).startswith("docs:")
                ):
                    approval = await approval_client.post(
                        f"{url}/{record['id']}/approve",
                        headers={"Authorization": f"Bearer {token}"},
                        json={"expected_version": record["version"]},
                    )
                    if approval.status_code != 200:
                        raise SystemExit(
                            f"Knowledge approval failed for {record['id']} with HTTP "
                            f"{approval.status_code}"
                        )
                    approved += 1
        print(f"approved_documented_count={approved}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Review tenant knowledge through Keycloak")
    parser.add_argument("--api-url", type=loopback_url, default="http://127.0.0.1:8090")
    parser.add_argument("--approve-documented", action="store_true")
    parser.add_argument("--authorize-approval", action="store_true")
    arguments = parser.parse_args()
    if arguments.approve_documented and not arguments.authorize_approval:
        parser.error("--approve-documented requires --authorize-approval")
    asyncio.run(run(arguments.api_url, approve_documented=arguments.approve_documented))


if __name__ == "__main__":
    main()
