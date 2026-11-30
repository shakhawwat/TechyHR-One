from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError

from app.core.database import AsyncSessionLocal
from app.core.exceptions import ResourceConflictError
from app.models.customer import Customer
from app.models.knowledge_document import (
    KnowledgeDocument,
    KnowledgeDocumentStatus,
    KnowledgeDocumentType,
)
from app.models.order import (
    FulfillmentStatus,
    Order,
    OrderStatus,
    PaymentStatus,
)
from app.models.support_agent import SupportAgentProfile
from app.models.support_queue import SupportQueue
from app.models.tenant import (
    LEGACY_TENANT_ID,
    TenantMembership,
    TenantMembershipRole,
)
from app.models.ticket import Ticket, TicketCategory, TicketPriority
from app.models.user import UserRole
from app.repositories.tenant import TenantRepository
from app.repositories.tenant_membership import TenantMembershipRepository
from app.services.tenant import TenantService
from app.services.tenant_membership import TenantMembershipService
from tests.conftest import create_test_user_direct


@pytest.mark.asyncio
async def test_tenant_creation_and_slug_uniqueness() -> None:
    async with AsyncSessionLocal() as session:
        service = TenantService(session)
        slug = f"tenant-{uuid4()}"

        tenant = await service.create_tenant(
            name="Tenant Foundation",
            slug=slug,
        )

        assert tenant.slug == slug

        repository = TenantRepository(session)
        assert await repository.get_by_id(tenant.id) == tenant
        assert await repository.get_by_slug(slug.upper()) == tenant

        with pytest.raises(ResourceConflictError):
            await service.create_tenant(
                name="Tenant Foundation Duplicate",
                slug=slug,
            )


@pytest.mark.asyncio
async def test_membership_uniqueness_and_per_tenant_roles() -> None:
    user = await create_test_user_direct(
        email=f"tenant-member-{uuid4()}@example.com",
        password="StrongPassword123!",
        full_name="Tenant Member",
        role=UserRole.SUPPORT_AGENT,
    )

    async with AsyncSessionLocal() as session:
        tenant_service = TenantService(session)
        membership_service = TenantMembershipService(session)
        tenant_a = await tenant_service.create_tenant(
            name="Tenant A",
            slug=f"tenant-a-{uuid4()}",
        )
        tenant_b = await tenant_service.create_tenant(
            name="Tenant B",
            slug=f"tenant-b-{uuid4()}",
        )

        membership_a = await membership_service.create_membership(
            tenant_id=tenant_a.id,
            user_id=user.id,
            role=TenantMembershipRole.SUPPORT_AGENT,
            is_active=True,
        )
        membership_b = await membership_service.create_membership(
            tenant_id=tenant_b.id,
            user_id=user.id,
            role=TenantMembershipRole.SUPERVISOR,
            is_active=False,
        )

        assert membership_a.role == TenantMembershipRole.SUPPORT_AGENT
        assert membership_a.is_active is True
        assert membership_b.role == TenantMembershipRole.SUPERVISOR
        assert membership_b.is_active is False
        tenant_a_id = tenant_a.id
        tenant_b_id = tenant_b.id
        membership_a_id = membership_a.id

        with pytest.raises(ResourceConflictError):
            await membership_service.create_membership(
                tenant_id=tenant_a_id,
                user_id=user.id,
                role=TenantMembershipRole.ADMINISTRATOR,
            )

        repository = TenantMembershipRepository(session)
        active_memberships = await repository.list_active_memberships_for_user(
            user.id,
        )
        active_by_tenant_id = {
            membership.tenant_id: membership
            for membership in active_memberships
        }
        assert active_by_tenant_id[tenant_a_id].id == membership_a_id
        assert active_by_tenant_id[tenant_a_id].role == (
            TenantMembershipRole.SUPPORT_AGENT
        )
        assert tenant_b_id not in active_by_tenant_id

    assert user.role == UserRole.SUPPORT_AGENT


@pytest.mark.asyncio
async def test_root_entities_receive_legacy_tenant_ownership() -> None:
    customer_user = await create_test_user_direct(
        email=f"tenant-customer-{uuid4()}@example.com",
        password="StrongPassword123!",
        full_name="Tenant Customer",
        role=UserRole.CUSTOMER,
    )
    agent_user = await create_test_user_direct(
        email=f"tenant-agent-{uuid4()}@example.com",
        password="StrongPassword123!",
        full_name="Tenant Agent",
        role=UserRole.SUPPORT_AGENT,
    )

    async with AsyncSessionLocal() as session:
        customer = Customer(
            user_id=customer_user.id,
            external_customer_id=f"ext-{uuid4()}",
        )
        session.add(customer)
        await session.flush()

        order = Order(
            customer_id=customer.id,
            order_number=f"ORDER-{uuid4()}",
            tracking_number=f"TRACK-{uuid4()}",
            status=OrderStatus.PENDING,
            payment_status=PaymentStatus.PENDING,
            fulfillment_status=FulfillmentStatus.UNFULFILLED,
            currency="USD",
            subtotal_amount=Decimal("10.00"),
            shipping_amount=Decimal("1.00"),
            tax_amount=Decimal("0.50"),
            total_amount=Decimal("11.50"),
        )
        session.add(order)
        await session.flush()

        ticket = Ticket(
            customer_id=customer.id,
            order_id=order.id,
            ticket_number=f"TEN-{uuid4()}",
            subject="Tenant foundation ticket",
            category=TicketCategory.GENERAL,
            priority=TicketPriority.NORMAL,
        )
        queue = SupportQueue(
            name=f"tenant_queue_{uuid4().hex}",
            display_name="Tenant Queue",
        )
        profile = SupportAgentProfile(
            user_id=agent_user.id,
            availability_status="available",
        )
        document = KnowledgeDocument(
            title="Tenant Foundation Knowledge",
            slug=f"tenant-foundation-{uuid4()}",
            document_type=KnowledgeDocumentType.OTHER,
            status=KnowledgeDocumentStatus.DRAFT,
            version=1,
            original_content="Tenant foundation content.",
            content_hash=uuid4().hex,
            language="en",
            created_by_id=agent_user.id,
        )
        session.add_all([ticket, queue, profile, document])
        await session.commit()

        for entity in (
            customer,
            order,
            ticket,
            queue,
            profile,
            document,
        ):
            await session.refresh(entity)
            assert entity.tenant_id == LEGACY_TENANT_ID


@pytest.mark.asyncio
async def test_same_user_customer_profiles_can_exist_in_two_tenants() -> None:
    user_a = await create_test_user_direct(
        email=f"tenant-customer-a-{uuid4()}@example.com",
        password="StrongPassword123!",
        full_name="Tenant Customer A",
        role=UserRole.CUSTOMER,
    )
    user_b = await create_test_user_direct(
        email=f"tenant-customer-b-{uuid4()}@example.com",
        password="StrongPassword123!",
        full_name="Tenant Customer B",
        role=UserRole.CUSTOMER,
    )

    async with AsyncSessionLocal() as session:
        tenant_service = TenantService(session)
        tenant_a = await tenant_service.create_tenant(
            name="Customer Tenant A",
            slug=f"customer-tenant-a-{uuid4()}",
        )
        tenant_b = await tenant_service.create_tenant(
            name="Customer Tenant B",
            slug=f"customer-tenant-b-{uuid4()}",
        )

        customer_a = Customer(
            tenant_id=tenant_a.id,
            user_id=user_a.id,
            external_customer_id=f"same-external-{uuid4()}",
        )
        customer_b = Customer(
            tenant_id=tenant_b.id,
            user_id=user_b.id,
            external_customer_id=f"same-external-{uuid4()}",
        )
        session.add_all([customer_a, customer_b])
        await session.commit()

        assert customer_a.tenant_id == tenant_a.id
        assert customer_b.tenant_id == tenant_b.id
        assert customer_a.id != customer_b.id


@pytest.mark.asyncio
async def test_membership_unique_constraint_is_database_enforced() -> None:
    user = await create_test_user_direct(
        email=f"tenant-db-constraint-{uuid4()}@example.com",
        password="StrongPassword123!",
        full_name="Tenant Constraint User",
        role=UserRole.CUSTOMER,
    )

    async with AsyncSessionLocal() as session:
        tenant = await TenantService(session).create_tenant(
            name="Constraint Tenant",
            slug=f"constraint-tenant-{uuid4()}",
        )
        session.add_all(
            [
                TenantMembership(
                    tenant_id=tenant.id,
                    user_id=user.id,
                    role=TenantMembershipRole.CUSTOMER,
                ),
                TenantMembership(
                    tenant_id=tenant.id,
                    user_id=user.id,
                    role=TenantMembershipRole.CUSTOMER,
                ),
            ]
        )

        with pytest.raises(IntegrityError):
            await session.commit()
