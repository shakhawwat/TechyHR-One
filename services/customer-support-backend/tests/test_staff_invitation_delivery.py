from app.services.staff_invitation_delivery import StaffInvitationDeliveryService


def test_invitation_url_appends_accept_path_to_frontend_origin(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.services.staff_invitation_delivery.settings.staff_invitation_url_base",
        "http://localhost:3000",
    )

    url = StaffInvitationDeliveryService().build_invitation_url("secure token")

    assert url == "http://localhost:3000/invite/accept?token=secure+token"


def test_invitation_url_preserves_existing_accept_path(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.services.staff_invitation_delivery.settings.staff_invitation_url_base",
        "http://localhost:3000/invite/accept",
    )

    url = StaffInvitationDeliveryService().build_invitation_url("secure-token")

    assert url == "http://localhost:3000/invite/accept?token=secure-token"


def test_invitation_email_html_escapes_user_controlled_fields() -> None:
    html = StaffInvitationDeliveryService._html_body(
        workspace_name="Workspace <script>",
        inviter_name="Admin & Co",
        role="Support Agent",
        expires_at="2026-08-25T01:00:00+00:00",
        invitation_url="http://localhost:3000/invite/accept?token=a&b",
    )

    assert "Workspace &lt;script&gt;" in html
    assert "Admin &amp; Co" in html
    assert 'href="http://localhost:3000/invite/accept?token=a&amp;b"' in html
    assert "<script>" not in html
