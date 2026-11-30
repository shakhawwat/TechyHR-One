from urllib.parse import parse_qs

from starlette.types import ASGIApp, Receive, Scope, Send


class WebhookQueryRedactionMiddleware:
    """Remove Meta verification secrets from the scope used by access logging."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] == "http"
            and scope.get("method") == "GET"
            and scope.get("path") == "/api/v1/webhooks/whatsapp"
        ):
            parsed = parse_qs(
                scope.get("query_string", b"").decode("utf-8", errors="replace"),
                keep_blank_values=True,
            )
            scope.setdefault("state", {})["whatsapp_verification_query"] = {
                key: values[0] if values else ""
                for key, values in parsed.items()
                if key in {"hub.mode", "hub.verify_token", "hub.challenge"}
            }
            scope["query_string"] = b""
        await self.app(scope, receive, send)
