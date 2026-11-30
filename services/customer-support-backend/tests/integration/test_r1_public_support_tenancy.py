from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from app.core.database import AsyncSessionLocal
from app.core.security import hash_password
from app.models.customer import Customer
from app.models.order import Order
from app.models.tenant import Tenant, TenantStatus
from app.models.user import User, UserAuthProvider, UserIdentityKind, UserRole
from app.models.ticket import Ticket


async def _setup_two_tenant_public_support_data():
    async with AsyncSessionLocal() as session:
        tenant_a = Tenant(
            name=f"R1 Public A {uuid4()}",
            slug=f"r1-public-a-{uuid4()}",
            status=TenantStatus.ACTIVE,
        )
        tenant_b = Tenant(
            name=f"R1 Public B {uuid4()}",
            slug=f"r1-public-b-{uuid4()}",
            status=TenantStatus.ACTIVE,
        )
        inactive = Tenant(
            name=f"R1 Public Inactive {uuid4()}",
            slug=f"r1-public-inactive-{uuid4()}",
            status=TenantStatus.INACTIVE,
        )
        user = User(
            email=f"sameperson-{uuid4()}@example.com",
            hashed_password=hash_password("StrongPassword123!"),
            full_name="Same Global Customer",
            role=UserRole.CUSTOMER,
            identity_kind=UserIdentityKind.CUSTOMER,
            auth_provider=UserAuthProvider.LEGACY_PASSWORD,
            password_login_enabled=True,
        )
        session.add_all([tenant_a, tenant_b, inactive, user])
        await session.flush()

        customer_a = Customer(
            tenant_id=tenant_a.id,
            user_id=user.id,
            external_customer_id="CUST-100",
        )
        customer_b = Customer(
            tenant_id=tenant_b.id,
            user_id=user.id,
            external_customer_id="CUST-100",
        )
        session.add_all([customer_a, customer_b])
        await session.flush()

        order_a = Order(
            tenant_id=tenant_a.id,
            customer_id=customer_a.id,
            order_number="10001",
            tracking_number="TRACK-100",
            currency="USD",
            subtotal_amount=Decimal("10.00"),
            shipping_amount=Decimal("0.00"),
            tax_amount=Decimal("0.00"),
            total_amount=Decimal("10.00"),
        )
        order_b = Order(
            tenant_id=tenant_b.id,
            customer_id=customer_b.id,
            order_number="10001",
            tracking_number="TRACK-100",
            currency="USD",
            subtotal_amount=Decimal("20.00"),
            shipping_amount=Decimal("0.00"),
            tax_amount=Decimal("0.00"),
            total_amount=Decimal("20.00"),
        )
        b_only_order = Order(
            tenant_id=tenant_b.id,
            customer_id=customer_b.id,
            order_number="B-ONLY-10001",
            tracking_number="B-ONLY-TRACK-100",
            currency="USD",
            subtotal_amount=Decimal("30.00"),
            shipping_amount=Decimal("0.00"),
            tax_amount=Decimal("0.00"),
            total_amount=Decimal("30.00"),
        )
        session.add_all([order_a, order_b, b_only_order])
        await session.commit()
        return {
            "tenant_a_id": str(tenant_a.id),
            "tenant_a_slug": tenant_a.slug,
            "tenant_b_id": str(tenant_b.id),
            "tenant_b_slug": tenant_b.slug,
            "inactive_slug": inactive.slug,
            "user_id": str(user.id),
            "email": user.email,
            "customer_a_id": str(customer_a.id),
            "customer_b_id": str(customer_b.id),
            "order_a_id": str(order_a.id),
            "order_b_id": str(order_b.id),
            "b_only_order_number": b_only_order.order_number,
        }


def _support_payload(*, email: str, order_number: str, tenant_id_injection: str | None = None):
    return {
        "customer_email": email,
        "customer_name": "Same Global Customer",
        "order_number": order_number,
        "subject": "Tenant scoped support request",
        "category": "general",
        "message": "Please help with this tenant scoped order.",
        "channel": "web",
        "metadata": {"tenant_id": tenant_id_injection} if tenant_id_injection else {},
    }


def test_public_support_resolves_workspace_slug_before_order_customer_and_ticket(
    client: TestClient,
) -> None:
    data = client.portal.call(_setup_two_tenant_public_support_data)

    evaluate_a = client.post(
        f"/support/workspaces/{data['tenant_a_slug']}/intake/evaluate",
        json={
            "issue_description": "Where is my order?",
            "order_number": "10001",
            "email": data["email"],
        },
    )
    evaluate_b = client.post(
        f"/support/workspaces/{data['tenant_b_slug']}/intake/evaluate",
        json={
            "issue_description": "Where is my order?",
            "order_number": "10001",
            "email": data["email"],
        },
    )
    cross = client.post(
        f"/support/workspaces/{data['tenant_a_slug']}/intake/evaluate",
        json={
            "issue_description": "Where is my order?",
            "order_number": data["b_only_order_number"],
            "email": data["email"],
        },
    )

    assert evaluate_a.status_code == 200
    assert evaluate_a.json()["order"]["id"] == data["order_a_id"]
    assert evaluate_b.status_code == 200
    assert evaluate_b.json()["order"]["id"] == data["order_b_id"]
    assert cross.status_code == 200
    assert cross.json()["order_verification_status"] == "order_not_found"
    assert cross.json()["order"] is None

    create_a = client.post(
        f"/support/workspaces/{data['tenant_a_slug']}/requests",
        headers={"Idempotency-Key": f"r1-a-{uuid4()}"},
        json=_support_payload(
            email=data["email"],
            order_number="10001",
            tenant_id_injection=data["tenant_b_id"],
        ),
    )
    assert create_a.status_code == 201, create_a.text

    async def _assert_ticket_tenant():
        async with AsyncSessionLocal() as session:
            ticket = await session.get(Ticket, UUID(create_a.json()["ticket_id"]))
            assert ticket is not None
            assert str(ticket.tenant_id) == data["tenant_a_id"]
            assert str(ticket.customer_id) == data["customer_a_id"]

    client.portal.call(_assert_ticket_tenant)

    unknown = client.post(
        "/support/workspaces/does-not-exist/intake/evaluate",
        json={"issue_description": "x", "order_number": "10001", "email": data["email"]},
    )
    inactive = client.post(
        f"/support/workspaces/{data['inactive_slug']}/intake/evaluate",
        json={"issue_description": "x", "order_number": "10001", "email": data["email"]},
    )
    assert unknown.status_code == 404
    assert inactive.status_code == 404


@pytest.mark.asyncio
async def test_same_global_user_and_business_identifiers_are_tenant_local() -> None:
    data = await _setup_two_tenant_public_support_data()
    async with AsyncSessionLocal() as session:
        duplicate_customer = Customer(
            tenant_id=UUID(data["tenant_a_id"]),
            user_id=UUID(data["user_id"]),
            external_customer_id="CUST-100-DUPLICATE-USER",
        )
        session.add(duplicate_customer)
        with pytest.raises(IntegrityError):
            await session.commit()
        await session.rollback()

        second_user = User(
            email=f"same-tenant-external-duplicate-{uuid4()}@example.com",
            hashed_password=hash_password("StrongPassword123!"),
            full_name="Second Tenant Customer",
            role=UserRole.CUSTOMER,
            identity_kind=UserIdentityKind.CUSTOMER,
            auth_provider=UserAuthProvider.LEGACY_PASSWORD,
            password_login_enabled=True,
        )
        session.add(second_user)
        await session.flush()
        duplicate_external = Customer(
            tenant_id=UUID(data["tenant_a_id"]),
            user_id=second_user.id,
            external_customer_id="CUST-100",
        )
        session.add(duplicate_external)
        with pytest.raises(IntegrityError):
            await session.commit()
        await session.rollback()

        duplicate_order = Order(
            tenant_id=UUID(data["tenant_a_id"]),
            customer_id=UUID(data["customer_a_id"]),
            order_number="10001",
            tracking_number=f"TRACK-DIFFERENT-{uuid4()}",
            currency="USD",
            subtotal_amount=Decimal("1.00"),
            shipping_amount=Decimal("0.00"),
            tax_amount=Decimal("0.00"),
            total_amount=Decimal("1.00"),
        )
        session.add(duplicate_order)
        with pytest.raises(IntegrityError):
            await session.commit()
        await session.rollback()

        duplicate_tracking = Order(
            tenant_id=UUID(data["tenant_a_id"]),
            customer_id=UUID(data["customer_a_id"]),
            order_number=f"ORD-{uuid4().hex[:16]}",
            tracking_number="TRACK-100",
            currency="USD",
            subtotal_amount=Decimal("1.00"),
            shipping_amount=Decimal("0.00"),
            tax_amount=Decimal("0.00"),
            total_amount=Decimal("1.00"),
        )
        session.add(duplicate_tracking)
        with pytest.raises(IntegrityError):
            await session.commit()
