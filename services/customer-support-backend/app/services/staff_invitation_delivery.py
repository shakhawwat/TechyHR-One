from __future__ import annotations

import asyncio
from dataclasses import dataclass
from html import escape
import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen

from app.core.config import settings
from app.models.staff_invitation import (
    StaffInvitation,
    StaffInvitationDeliveryStatus,
)


@dataclass(frozen=True)
class InvitationDeliveryResult:
    status: str
    invitation_url: str
    error: str | None = None


class StaffInvitationDeliveryService:
    """Invitation-specific delivery adapter.

    The default truthful workflow is copy-link delivery. If a transactional
    provider is configured, delivery is attempted after the invitation truth is
    committed. Provider failure never invalidates the invitation token.
    """

    def build_invitation_url(self, invitation_token: str) -> str:
        base_url = settings.staff_invitation_url_base.strip().rstrip("/")
        parsed = urlsplit(base_url)
        base_path = parsed.path.rstrip("/")
        accept_path = (
            base_path
            if base_path.endswith("/invite/accept")
            else f"{base_path}/invite/accept" if base_path else "/invite/accept"
        )
        token_query = urlencode({"token": invitation_token})
        query = f"{parsed.query}&{token_query}" if parsed.query else token_query
        return urlunsplit(
            (
                parsed.scheme,
                parsed.netloc,
                accept_path,
                query,
                parsed.fragment,
            )
        )

    async def deliver(
        self,
        *,
        invitation: StaffInvitation,
        invitation_token: str,
        workspace_name: str,
        inviter_name: str,
    ) -> InvitationDeliveryResult:
        invitation_url = self.build_invitation_url(invitation_token)
        if self._provider_name() == "resend":
            if not settings.resend_api_key or not settings.email_from:
                return InvitationDeliveryResult(
                    status=StaffInvitationDeliveryStatus.COPY_LINK,
                    invitation_url=invitation_url,
                    error=None,
                )

            try:
                await self._send_resend_email(
                    to_email=invitation.invited_email,
                    from_email=settings.email_from,
                    subject=f"You're invited to join {workspace_name} on SupportOps",
                    html=self._html_body(
                        workspace_name=workspace_name,
                        inviter_name=inviter_name,
                        role=self._role_label(str(invitation.intended_role)),
                        expires_at=invitation.expires_at.isoformat(),
                        invitation_url=invitation_url,
                    ),
                    text=self._text_body(
                        workspace_name=workspace_name,
                        inviter_name=inviter_name,
                        role=self._role_label(str(invitation.intended_role)),
                        expires_at=invitation.expires_at.isoformat(),
                        invitation_url=invitation_url,
                    ),
                )
            except Exception as exc:
                return InvitationDeliveryResult(
                    status=StaffInvitationDeliveryStatus.FAILED,
                    invitation_url=invitation_url,
                    error=self._safe_error(exc),
                )

            return InvitationDeliveryResult(
                status=StaffInvitationDeliveryStatus.SENT,
                invitation_url=invitation_url,
                error=None,
            )

        return InvitationDeliveryResult(
            status=StaffInvitationDeliveryStatus.COPY_LINK,
            invitation_url=invitation_url,
            error=None,
        )

    @staticmethod
    def _provider_name() -> str:
        return settings.staff_invitation_email_provider.strip().lower()

    @staticmethod
    def _role_label(role: str) -> str:
        return {
            "support_agent": "Support Agent",
            "supervisor": "Supervisor",
            "administrator": "Administrator",
        }.get(role, role.replace("_", " ").title())

    @staticmethod
    def _safe_error(exc: Exception) -> str:
        if isinstance(exc, HTTPError):
            return f"Email provider returned HTTP {exc.code}."
        if isinstance(exc, URLError):
            return "Email provider is unreachable."
        message = str(exc).strip()
        if not message:
            return "Email provider delivery failed."
        return message[:240]

    @staticmethod
    def _html_body(
        *,
        workspace_name: str,
        inviter_name: str,
        role: str,
        expires_at: str,
        invitation_url: str,
    ) -> str:
        safe_workspace = escape(workspace_name)
        safe_inviter = escape(inviter_name)
        safe_role = escape(role)
        safe_expires_at = escape(expires_at)
        safe_invitation_url = escape(invitation_url, quote=True)
        return (
            "<p>"
            f"{safe_inviter} invited you to join {safe_workspace} on SupportOps "
            f"as a {safe_role}."
            "</p>"
            f'<p><a href="{safe_invitation_url}">Accept invitation</a></p>'
            f"<p>This invitation expires on {safe_expires_at}.</p>"
            "<p>If you weren't expecting this invitation, you can ignore this email.</p>"
        )

    @staticmethod
    def _text_body(
        *,
        workspace_name: str,
        inviter_name: str,
        role: str,
        expires_at: str,
        invitation_url: str,
    ) -> str:
        return (
            f"{inviter_name} invited you to join {workspace_name} on SupportOps "
            f"as a {role}.\n\n"
            f"Accept invitation: {invitation_url}\n\n"
            f"This invitation expires on {expires_at}.\n\n"
            "If you weren't expecting this invitation, you can ignore this email."
        )

    async def _send_resend_email(
        self,
        *,
        to_email: str,
        from_email: str,
        subject: str,
        html: str,
        text: str,
    ) -> None:
        await asyncio.to_thread(
            self._send_resend_email_sync,
            to_email=to_email,
            from_email=from_email,
            subject=subject,
            html=html,
            text=text,
        )

    @staticmethod
    def _send_resend_email_sync(
        *,
        to_email: str,
        from_email: str,
        subject: str,
        html: str,
        text: str,
    ) -> None:
        body = json.dumps(
            {
                "from": from_email,
                "to": [to_email],
                "subject": subject,
                "html": html,
                "text": text,
            }
        ).encode("utf-8")
        request = Request(
            "https://api.resend.com/emails",
            data=body,
            method="POST",
            headers={
                "Authorization": f"Bearer {settings.resend_api_key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
        )
        with urlopen(request, timeout=settings.email_timeout_seconds) as response:
            if response.status >= 400:
                raise RuntimeError(f"Email provider returned HTTP {response.status}.")
