from uuid import uuid4
from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.models.tenant import LEGACY_TENANT_ID
from app.services.sla_alerts import SLAAlertScanResult, SLAAlertService


def create_user(
    client: TestClient,
    *,
    role: str = "customer",
) -> dict[str, object]:
    response = client.post(
        "/users",
        json={
            "email": f"notification-user-{uuid4()}@example.com",
            "password": "StrongPassword123!",
            "full_name": "Notification Test User",
            "role": role,
        },
    )
    assert response.status_code == 201
    return response.json()


def login_as(
    client: TestClient,
    user: dict[str, object],
) -> str:
    response = client.post(
        "/auth/login",
        data={
            "username": user["email"],
            "password": "StrongPassword123!",
        },
    )
    assert response.status_code == 200
    return response.json()["access_token"]


def test_customer_cannot_list_notifications(
    client: TestClient,
) -> None:
    customer = create_user(client)
    original_auth = client.headers.get("Authorization")
    client.headers.update(
        {"Authorization": f"Bearer {login_as(client, customer)}"}
    )

    response = client.get("/notifications")

    assert response.status_code == 403
    if original_auth is not None:
        client.headers.update({"Authorization": original_auth})


def test_staff_can_list_own_notifications(
    client: TestClient,
) -> None:
    staff = create_user(client, role="support_agent")
    original_auth = client.headers.get("Authorization")
    client.headers.update(
        {"Authorization": f"Bearer {login_as(client, staff)}"}
    )

    response = client.get("/notifications")

    assert response.status_code == 200
    assert response.json()["items"] == []
    if original_auth is not None:
        client.headers.update({"Authorization": original_auth})


def test_unread_count(
    client: TestClient,
) -> None:
    staff = create_user(client, role="support_agent")
    original_auth = client.headers.get("Authorization")
    client.headers.update(
        {"Authorization": f"Bearer {login_as(client, staff)}"}
    )

    response = client.get("/notifications/unread-count")

    assert response.status_code == 200
    assert response.json()["unread_count"] == 0
    if original_auth is not None:
        client.headers.update({"Authorization": original_auth})


def test_supervisor_can_run_sla_scan(
    client: TestClient,
    monkeypatch,
) -> None:
    async def fake_scan_due_alerts(
        self: SLAAlertService,
        *,
        tenant_id,
    ) -> SLAAlertScanResult:
        assert tenant_id == LEGACY_TENANT_ID
        return SLAAlertScanResult(
            evaluated_at=datetime.now(timezone.utc),
            evaluated_cases=0,
            warnings_created=0,
            breaches_created=0,
            duplicates_suppressed=0,
            cases_skipped=0,
        )

    monkeypatch.setattr(
        SLAAlertService,
        "scan_due_alerts",
        fake_scan_due_alerts,
    )

    response = client.post("/notifications/sla/scan")

    assert response.status_code == 200
    assert set(response.json()) == {
        "evaluated_at",
        "evaluated_cases",
        "warnings_created",
        "breaches_created",
        "duplicates_suppressed",
        "cases_skipped",
    }


def test_staff_cannot_run_sla_scan(
    client: TestClient,
) -> None:
    staff = create_user(client, role="support_agent")
    original_auth = client.headers.get("Authorization")
    client.headers.update(
        {"Authorization": f"Bearer {login_as(client, staff)}"}
    )

    response = client.post("/notifications/sla/scan")

    assert response.status_code == 403
    if original_auth is not None:
        client.headers.update({"Authorization": original_auth})
