from uuid import UUID, uuid4

from fastapi.testclient import TestClient

from app.core.database import AsyncSessionLocal
from app.core.security import hash_password
from app.models.conversation import Conversation, ConversationChannel
from app.models.customer import Customer
from app.models.message import Message, MessageSenderType, MessageVisibility
from app.models.message_attachment import MessageAttachment
from app.models.tenant import Tenant, TenantMembership, TenantMembershipRole, TenantStatus
from app.models.ticket import Ticket, TicketCategory
from app.models.user import User, UserAuthProvider, UserIdentityKind, UserRole
from app.services.customer_portal_claim import CustomerPortalClaimService


PASSWORD = "StrongPassword123!"


async def _setup_storage_context():
    async with AsyncSessionLocal() as session:
        tenant_a = Tenant(
            name=f"R1 Storage A {uuid4()}",
            slug=f"r1-storage-a-{uuid4()}",
            status=TenantStatus.ACTIVE,
        )
        tenant_b = Tenant(
            name=f"R1 Storage B {uuid4()}",
            slug=f"r1-storage-b-{uuid4()}",
            status=TenantStatus.ACTIVE,
        )
        customer_user = User(
            email=f"r1-storage-customer-{uuid4()}@example.com",
            hashed_password=None,
            full_name="R1 Storage Customer",
            role=UserRole.CUSTOMER,
            identity_kind=UserIdentityKind.CUSTOMER,
            auth_provider=UserAuthProvider.CUSTOMER_PORTAL,
            password_login_enabled=False,
        )
        admin = User(
            email=f"r1-storage-admin-{uuid4()}@example.com",
            hashed_password=hash_password(PASSWORD),
            full_name="R1 Storage Admin",
            role=UserRole.ADMINISTRATOR,
            identity_kind=UserIdentityKind.STAFF,
            auth_provider=UserAuthProvider.LEGACY_PASSWORD,
            password_login_enabled=True,
        )
        assigned_agent = User(
            email=f"r1-storage-assigned-{uuid4()}@example.com",
            hashed_password=hash_password(PASSWORD),
            full_name="R1 Storage Assigned Agent",
            role=UserRole.SUPPORT_AGENT,
            identity_kind=UserIdentityKind.STAFF,
            auth_provider=UserAuthProvider.LEGACY_PASSWORD,
            password_login_enabled=True,
        )
        other_agent = User(
            email=f"r1-storage-other-{uuid4()}@example.com",
            hashed_password=hash_password(PASSWORD),
            full_name="R1 Storage Other Agent",
            role=UserRole.SUPPORT_AGENT,
            identity_kind=UserIdentityKind.STAFF,
            auth_provider=UserAuthProvider.LEGACY_PASSWORD,
            password_login_enabled=True,
        )
        session.add_all([tenant_a, tenant_b, customer_user, admin, assigned_agent, other_agent])
        await session.flush()
        session.add_all(
            [
                TenantMembership(tenant_id=tenant_a.id, user_id=admin.id, role=TenantMembershipRole.ADMINISTRATOR),
                TenantMembership(tenant_id=tenant_b.id, user_id=admin.id, role=TenantMembershipRole.ADMINISTRATOR),
                TenantMembership(tenant_id=tenant_a.id, user_id=assigned_agent.id, role=TenantMembershipRole.SUPPORT_AGENT),
                TenantMembership(tenant_id=tenant_a.id, user_id=other_agent.id, role=TenantMembershipRole.SUPPORT_AGENT),
            ]
        )
        customer = Customer(tenant_id=tenant_a.id, user_id=customer_user.id)
        other_tenant_customer = Customer(tenant_id=tenant_b.id, user_id=customer_user.id)
        session.add_all([customer, other_tenant_customer])
        await session.flush()
        ticket = Ticket(
            tenant_id=tenant_a.id,
            customer_id=customer.id,
            assigned_to_id=assigned_agent.id,
            ticket_number=f"TKT-R1-{uuid4().hex[:8]}",
            subject="R1 storage ticket",
            category=TicketCategory.GENERAL,
            created_by_source="test",
        )
        other_ticket = Ticket(
            tenant_id=tenant_b.id,
            customer_id=other_tenant_customer.id,
            ticket_number=f"TKT-R1B-{uuid4().hex[:8]}",
            subject="R1 other tenant storage ticket",
            category=TicketCategory.GENERAL,
            created_by_source="test",
        )
        session.add_all([ticket, other_ticket])
        await session.flush()
        conversation = Conversation(ticket_id=ticket.id, channel=ConversationChannel.WEB_CHAT)
        session.add(conversation)
        await session.flush()
        claim, raw_claim_token = await CustomerPortalClaimService(session).create_claim(
            user=customer_user,
            customer=customer,
            ticket=ticket,
            conversation=conversation,
        )
        await session.commit()
        return {
            "tenant_a_id": str(tenant_a.id),
            "tenant_b_id": str(tenant_b.id),
            "ticket_id": str(ticket.id),
            "other_ticket_id": str(other_ticket.id),
            "conversation_id": str(conversation.id),
            "admin_email": admin.email,
            "assigned_email": assigned_agent.email,
            "other_email": other_agent.email,
            "claim_token": raw_claim_token,
            "claim_id": str(claim.id),
        }


def _login(client: TestClient, email: str) -> str:
    response = client.post(
        "/auth/login",
        data={"username": email, "password": PASSWORD},
    )
    assert response.status_code == 200
    return response.json()["access_token"]


def _exchange_claim(client: TestClient, claim_token: str) -> str:
    response = client.post(
        "/customer/portal/claims/exchange",
        json={"token": claim_token},
    )
    assert response.status_code == 200
    return response.json()["access_token"]


def test_customer_portal_storage_upload_download_is_claim_scoped(
    client: TestClient,
) -> None:
    data = client.portal.call(_setup_storage_context)
    customer_token = _exchange_claim(client, data["claim_token"])
    headers = {"Authorization": f"Bearer {customer_token}"}

    upload = client.post(
        "/storage/upload",
        headers=headers,
        data={"ticket_id": data["ticket_id"]},
        files={"file": ("photo.txt", b"customer-photo", "text/plain")},
    )
    assert upload.status_code == 201, upload.text
    storage_key = upload.json()["storage_key"]
    assert storage_key.startswith(f"tenants/{data['tenant_a_id']}/")

    follow_up = client.post(
        f"/customer/tickets/{data['ticket_id']}/messages",
        headers=headers,
        json={
            "content": "Photo attached.",
            "idempotency_key": f"r1-followup-{uuid4()}",
            "attachments": [
                {
                    "storage_key": storage_key,
                    "file_name": "photo.txt",
                    "content_type": "text/plain",
                    "file_size_bytes": 14,
                }
            ],
        },
    )
    assert follow_up.status_code == 201, follow_up.text

    download = client.get(f"/storage/download/{storage_key}", headers=headers)
    assert download.status_code == 200
    assert download.content == b"customer-photo"

    other_ticket_upload = client.post(
        "/storage/upload",
        headers=headers,
        data={"ticket_id": data["other_ticket_id"]},
        files={"file": ("other.txt", b"other", "text/plain")},
    )
    assert other_ticket_upload.status_code == 404


def test_staff_storage_requires_selected_tenant_and_ticket_visibility(
    client: TestClient,
) -> None:
    data = client.portal.call(_setup_storage_context)
    admin_token = _login(client, data["admin_email"])
    assigned_token = _login(client, data["assigned_email"])
    other_token = _login(client, data["other_email"])

    no_tenant = client.post(
        "/storage/upload",
        headers={"Authorization": f"Bearer {admin_token}"},
        data={"ticket_id": data["ticket_id"]},
        files={"file": ("staff.txt", b"staff-file", "text/plain")},
    )
    assert no_tenant.status_code == 409

    upload = client.post(
        "/storage/upload",
        headers={
            "Authorization": f"Bearer {admin_token}",
            "X-Tenant-ID": data["tenant_a_id"],
        },
        data={"ticket_id": data["ticket_id"]},
        files={"file": ("staff.txt", b"staff-file", "text/plain")},
    )
    assert upload.status_code == 201, upload.text
    storage_key = upload.json()["storage_key"]

    async def _attach_staff_message():
        async with AsyncSessionLocal() as session:
            message = Message(
                conversation_id=UUID(data["conversation_id"]),
                sender_id=None,
                sender_type=MessageSenderType.SYSTEM,
                visibility=MessageVisibility.CUSTOMER_VISIBLE,
                content="Staff attachment.",
                model_generated=False,
            )
            session.add(message)
            await session.flush()
            session.add(
                MessageAttachment(
                    message_id=message.id,
                    storage_key=storage_key,
                    file_name="staff.txt",
                    content_type="text/plain",
                    file_size_bytes=10,
                )
            )
            await session.commit()

    client.portal.call(_attach_staff_message)

    assigned_download = client.get(
        f"/storage/download/{storage_key}",
        headers={
            "Authorization": f"Bearer {assigned_token}",
            "X-Tenant-ID": data["tenant_a_id"],
        },
    )
    other_download = client.get(
        f"/storage/download/{storage_key}",
        headers={
            "Authorization": f"Bearer {other_token}",
            "X-Tenant-ID": data["tenant_a_id"],
        },
    )
    wrong_tenant = client.get(
        f"/storage/download/{storage_key}",
        headers={
            "Authorization": f"Bearer {admin_token}",
            "X-Tenant-ID": data["tenant_b_id"],
        },
    )
    assert assigned_download.status_code == 200
    assert assigned_download.content == b"staff-file"
    assert other_download.status_code == 404
    assert wrong_tenant.status_code == 404
