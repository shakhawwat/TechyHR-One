from uuid import UUID, uuid4

from fastapi.testclient import TestClient

from app.core.database import AsyncSessionLocal
from app.models.agent_run import AgentRun, AgentRunStatus
from app.models.approval_request import ApprovalRequest, ApprovalStatus
from app.models.tenant import TenantMembershipRole
from app.models.user import UserRole
from app.schemas.user import UserCreate
from app.services.tenant import TenantService
from app.services.tenant_membership import TenantMembershipService
from app.services.user import UserService


PASSWORD = "StrongPassword123!"


async def _create_user_direct(
    *,
    role: UserRole,
    name: str = "Tenant T6 User",
):
    async with AsyncSessionLocal() as session:
        return await UserService(session).create_user(
            UserCreate(
                email=f"tenant-t6-{role.value}-{uuid4()}@example.com",
                password=PASSWORD,
                full_name=name,
                role=role,
            )
        )


async def _create_tenant_direct(*, label: str):
    async with AsyncSessionLocal() as session:
        return await TenantService(session).create_tenant(
            name=f"T6 Tenant {label}",
            slug=f"t6-tenant-{label.lower()}-{uuid4()}",
        )


async def _create_membership_direct(*, tenant_id, user_id, role):
    async with AsyncSessionLocal() as session:
        return await TenantMembershipService(session).create_membership(
            tenant_id=tenant_id,
            user_id=user_id,
            role=role,
        )


async def _create_pending_approval_direct(
    *,
    ticket_id,
    conversation_id,
    message_id,
    requested_by_id,
):
    ticket_uuid = ticket_id if isinstance(ticket_id, UUID) else UUID(ticket_id)
    conversation_uuid = (
        conversation_id
        if isinstance(conversation_id, UUID)
        else UUID(conversation_id)
    )
    message_uuid = message_id if isinstance(message_id, UUID) else UUID(message_id)
    requested_by_uuid = (
        requested_by_id
        if isinstance(requested_by_id, UUID)
        else UUID(str(requested_by_id))
    )
    async with AsyncSessionLocal() as session:
        run = AgentRun(
            ticket_id=ticket_uuid,
            conversation_id=conversation_uuid,
            triggering_message_id=message_uuid,
            status=AgentRunStatus.WAITING_FOR_APPROVAL,
            workflow_name="support_ticket_workflow",
            workflow_version="1.0.0",
            requires_approval=True,
            state_json={"test": "tenant_t6"},
        )
        session.add(run)
        await session.flush()
        approval = ApprovalRequest(
            agent_run_id=run.id,
            requested_by_id=requested_by_uuid,
            status=ApprovalStatus.PENDING,
            reason="Tenant scoped approval regression.",
            draft_content="Tenant scoped draft.",
            approval_metadata={"action_type": "draft_review"},
        )
        session.add(approval)
        await session.commit()
        await session.refresh(run)
        await session.refresh(approval)
        return run.id, approval.id


def _login(client: TestClient, *, email: str) -> str:
    response = client.post(
        "/auth/login",
        data={"username": email, "password": PASSWORD},
    )
    assert response.status_code == 200
    return response.json()["access_token"]


def _headers(token: str, tenant_id) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "X-Tenant-ID": str(tenant_id),
    }


def _setup_staff_for_two_tenants(client: TestClient):
    supervisor = client.portal.call(
        _create_user_direct,
        role=UserRole.SUPERVISOR,
        name="T6 Supervisor",
    )
    administrator = client.portal.call(
        _create_user_direct,
        role=UserRole.ADMINISTRATOR,
        name="T6 Administrator",
    )
    tenant_a = client.portal.call(_create_tenant_direct, label="A")
    tenant_b = client.portal.call(_create_tenant_direct, label="B")
    for tenant in (tenant_a, tenant_b):
        client.portal.call(
            _create_membership_direct,
            tenant_id=tenant.id,
            user_id=supervisor.id,
            role=TenantMembershipRole.SUPERVISOR,
        )
        client.portal.call(
            _create_membership_direct,
            tenant_id=tenant.id,
            user_id=administrator.id,
            role=TenantMembershipRole.ADMINISTRATOR,
        )
    return (
        supervisor,
        tenant_a,
        tenant_b,
        _login(client, email=supervisor.email),
        _login(client, email=administrator.email),
    )


def _create_customer(client: TestClient, *, token: str, tenant):
    user = client.portal.call(_create_user_direct, role=UserRole.CUSTOMER)
    response = client.post(
        "/customers",
        headers=_headers(token, tenant.id),
        json={
            "user_id": str(user.id),
            "external_customer_id": f"T6-{uuid4()}",
            "metadata_json": {},
        },
    )
    assert response.status_code == 201, response.text
    return user, response.json()


def _create_ticket_context(client: TestClient, *, token: str, tenant):
    customer_user, customer = _create_customer(
        client,
        token=token,
        tenant=tenant,
    )
    ticket_response = client.post(
        "/tickets",
        headers=_headers(token, tenant.id),
        json={
            "customer_id": customer["id"],
            "subject": "Tenant scoped AI request",
            "category": "general",
            "priority": "normal",
        },
    )
    assert ticket_response.status_code == 201, ticket_response.text
    ticket = ticket_response.json()

    conversation_response = client.post(
        "/conversations",
        headers=_headers(token, tenant.id),
        json={
            "ticket_id": ticket["id"],
            "channel": "web_chat",
        },
    )
    assert conversation_response.status_code == 201, conversation_response.text
    conversation = conversation_response.json()

    message_response = client.post(
        "/messages",
        headers=_headers(token, tenant.id),
        json={
            "conversation_id": conversation["id"],
            "sender_type": "system",
            "visibility": "staff_only",
            "content": "Please review this tenant-scoped ticket.",
            "model_generated": False,
            "message_metadata": {},
        },
    )
    assert message_response.status_code == 201, message_response.text
    return {
        "customer_user": customer_user,
        "customer": customer,
        "ticket": ticket,
        "conversation": conversation,
        "message": message_response.json(),
    }


def _process_payload(context: dict[str, object]) -> dict[str, str]:
    conversation = context["conversation"]
    message = context["message"]
    return {
        "conversation_id": conversation["id"],
        "triggering_message_id": message["id"],
        "workflow_name": "support_ticket_workflow",
        "workflow_version": "1.0.0",
    }


def test_tenant_scopes_approval_reads_actions_and_agent_run_lists(
    client: TestClient,
) -> None:
    supervisor, tenant_a, tenant_b, supervisor_token, admin_token = (
        _setup_staff_for_two_tenants(client)
    )
    context_b = _create_ticket_context(
        client,
        token=admin_token,
        tenant=tenant_b,
    )
    run_b_id, approval_b_id = client.portal.call(
        _create_pending_approval_direct,
        ticket_id=context_b["ticket"]["id"],
        conversation_id=context_b["conversation"]["id"],
        message_id=context_b["message"]["id"],
        requested_by_id=supervisor.id,
    )

    assert client.get(
        f"/ai/runs/{run_b_id}",
        headers=_headers(supervisor_token, tenant_a.id),
    ).status_code == 404
    assert client.get(
        f"/ai/approvals/{approval_b_id}",
        headers=_headers(supervisor_token, tenant_a.id),
    ).status_code == 404
    assert client.post(
        f"/ai/approvals/{approval_b_id}/approve",
        headers=_headers(supervisor_token, tenant_a.id),
        json={"reviewer_notes": "wrong tenant"},
    ).status_code == 404
    assert client.post(
        f"/ai/approvals/{approval_b_id}/reject",
        headers=_headers(supervisor_token, tenant_a.id),
        json={"reviewer_notes": "wrong tenant"},
    ).status_code == 404

    run_list_a = client.get(
        "/agent-runs",
        headers=_headers(supervisor_token, tenant_a.id),
    )
    assert run_list_a.status_code == 200
    assert str(run_b_id) not in {
        item["id"] for item in run_list_a.json()["items"]
    }

    approval_list_a = client.get(
        "/approvals",
        headers=_headers(supervisor_token, tenant_a.id),
    )
    assert approval_list_a.status_code == 200
    assert str(approval_b_id) not in {
        item["id"] for item in approval_list_a.json()["items"]
    }

    approval_b = client.get(
        f"/ai/approvals/{approval_b_id}",
        headers=_headers(supervisor_token, tenant_b.id),
    )
    assert approval_b.status_code == 200
    assert approval_b.json()["id"] == str(approval_b_id)

    approve_b = client.post(
        f"/ai/approvals/{approval_b_id}/approve",
        headers=_headers(supervisor_token, tenant_b.id),
        json={"reviewer_notes": "same tenant"},
    )
    assert approve_b.status_code == 200, approve_b.text
    assert approve_b.json()["approval"]["status"] == "approved"


def test_tenant_scopes_ai_processing_and_context_references(
    client: TestClient,
) -> None:
    _, tenant_a, tenant_b, supervisor_token, admin_token = (
        _setup_staff_for_two_tenants(client)
    )
    context_a = _create_ticket_context(
        client,
        token=admin_token,
        tenant=tenant_a,
    )
    context_b = _create_ticket_context(
        client,
        token=admin_token,
        tenant=tenant_b,
    )

    cross_ticket = client.post(
        f"/ai/tickets/{context_b['ticket']['id']}/process",
        headers=_headers(supervisor_token, tenant_a.id),
        json=_process_payload(context_b),
    )
    assert cross_ticket.status_code == 404

    cross_context = client.post(
        f"/ai/tickets/{context_a['ticket']['id']}/process",
        headers=_headers(supervisor_token, tenant_a.id),
        json=_process_payload(context_b),
    )
    assert cross_context.status_code == 422

    same_tenant = client.post(
        f"/ai/tickets/{context_a['ticket']['id']}/process",
        headers=_headers(supervisor_token, tenant_a.id),
        json=_process_payload(context_a),
    )
    assert same_tenant.status_code == 201, same_tenant.text
    run = same_tenant.json()
    assert run["ticket_id"] == context_a["ticket"]["id"]

    get_run = client.get(
        f"/ai/runs/{run['id']}",
        headers=_headers(supervisor_token, tenant_a.id),
    )
    assert get_run.status_code == 200
    assert get_run.json()["id"] == run["id"]


def test_tenant_scopes_storage_download_and_prevents_upload_spoofing(
    client: TestClient,
) -> None:
    _, tenant_a, tenant_b, supervisor_token, admin_token = (
        _setup_staff_for_two_tenants(client)
    )
    context_a = _create_ticket_context(
        client,
        token=admin_token,
        tenant=tenant_a,
    )
    context_b = _create_ticket_context(
        client,
        token=admin_token,
        tenant=tenant_b,
    )

    upload = client.post(
        "/storage/upload",
        headers=_headers(supervisor_token, tenant_a.id),
        data={"ticket_id": context_a["ticket"]["id"]},
        files={"file": ("evidence.txt", b"tenant-a-evidence", "text/plain")},
    )
    assert upload.status_code == 201, upload.text
    storage_key = upload.json()["storage_key"]
    assert storage_key.startswith(f"tenants/{tenant_a.id}/")

    attach_a = client.post(
        "/messages",
        headers=_headers(supervisor_token, tenant_a.id),
        json={
            "conversation_id": context_a["conversation"]["id"],
            "sender_type": "system",
            "visibility": "staff_only",
            "content": "Tenant A attachment.",
            "model_generated": False,
            "message_metadata": {},
            "attachments": [
                {
                    "storage_key": storage_key,
                    "file_name": "evidence.txt",
                    "content_type": "text/plain",
                    "file_size_bytes": 17,
                }
            ],
        },
    )
    assert attach_a.status_code == 201, attach_a.text

    same_tenant_download = client.get(
        f"/storage/download/{storage_key}",
        headers=_headers(supervisor_token, tenant_a.id),
    )
    assert same_tenant_download.status_code == 200
    assert same_tenant_download.content == b"tenant-a-evidence"

    cross_tenant_download = client.get(
        f"/storage/download/{storage_key}",
        headers=_headers(supervisor_token, tenant_b.id),
    )
    assert cross_tenant_download.status_code == 404

    spoof_attachment = client.post(
        "/messages",
        headers=_headers(supervisor_token, tenant_b.id),
        json={
            "conversation_id": context_b["conversation"]["id"],
            "sender_type": "system",
            "visibility": "staff_only",
            "content": "Spoofed attachment.",
            "model_generated": False,
            "message_metadata": {},
            "attachments": [
                {
                    "storage_key": storage_key,
                    "file_name": "spoof.txt",
                    "content_type": "text/plain",
                    "file_size_bytes": 17,
                }
            ],
        },
    )
    assert spoof_attachment.status_code == 422
