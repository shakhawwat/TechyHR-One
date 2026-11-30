import argparse
import asyncio
import hashlib
import logging
import os
import random
import sys
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.core.security import hash_password
from app.models.agent_queue_membership import AgentQueueMembership
from app.models.customer import Customer
from app.models.knowledge_chunk import KnowledgeChunk
from app.models.knowledge_document import (
    KnowledgeDocument,
    KnowledgeDocumentStatus,
    KnowledgeDocumentType,
)
from app.models.order import FulfillmentStatus, Order, OrderStatus, PaymentStatus
from app.models.order_item import OrderItem
from app.models.support_agent import SupportAgentProfile
from app.models.support_queue import SupportQueue
from app.models.tenant import (
    LEGACY_TENANT_ID,
    Tenant,
    TenantMembership,
    TenantMembershipRole,
)
from app.models.user import User, UserAuthProvider, UserIdentityKind, UserRole
from app.services.queue_bootstrap import QUEUE_BOOTSTRAP_DEFINITIONS

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("simulation_seed")


async def _ensure_tenant_membership(
    session,
    *,
    tenant_id: uuid.UUID,
    user: User,
    role: UserRole,
) -> None:
    membership = (
        await session.execute(
            select(TenantMembership).where(
                TenantMembership.tenant_id == tenant_id,
                TenantMembership.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    tenant_role = TenantMembershipRole(role.value)
    if membership is None:
        session.add(
            TenantMembership(
                tenant_id=tenant_id,
                user_id=user.id,
                role=tenant_role,
                is_active=True,
            )
        )
        return

    membership.role = tenant_role
    membership.is_active = True


@dataclass(frozen=True)
class SimulationSeedSummary:
    tenant_name: str
    tenant_slug: str
    tenant_id: uuid.UUID
    staff_count: int
    queue_count: int
    knowledge_document_count: int
    customer_count: int
    order_count: int
    demo_conversation_count: int


async def resolve_seed_tenant(session, tenant_slug: str | None) -> Tenant:
    if tenant_slug is None:
        tenant = await session.get(Tenant, LEGACY_TENANT_ID)
        if tenant is None:
            raise ValueError(
                f"Legacy tenant {LEGACY_TENANT_ID} was not found."
            )
        return tenant

    slug = tenant_slug.strip()
    if not slug:
        raise ValueError("--tenant must be a non-empty tenant slug.")

    tenant = (
        await session.execute(
            select(Tenant).where(Tenant.slug == slug)
        )
    ).scalar_one_or_none()
    if tenant is None:
        raise ValueError(
            f"Tenant with slug '{slug}' was not found. "
            "Create the workspace first; simulation seeding will not create tenants."
        )

    return tenant


async def _ensure_seed_queues(
    session,
    *,
    tenant_id: uuid.UUID,
) -> dict[str, SupportQueue]:
    result = await session.execute(
        select(SupportQueue).where(
            SupportQueue.tenant_id == tenant_id,
            SupportQueue.name.in_(
                tuple(
                    definition.name
                    for definition in QUEUE_BOOTSTRAP_DEFINITIONS
                )
            ),
        )
    )
    existing_by_name = {
        queue.name: queue
        for queue in result.scalars().all()
    }

    queues_by_name: dict[str, SupportQueue] = {}
    for definition in QUEUE_BOOTSTRAP_DEFINITIONS:
        queue = existing_by_name.get(definition.name)
        if queue is None:
            queue = SupportQueue(
                tenant_id=tenant_id,
                name=definition.name,
                display_name=definition.display_name,
                description=definition.description,
                requires_supervisor=definition.requires_supervisor,
                max_active_assignments_per_agent=(
                    definition.max_active_assignments_per_agent
                ),
            )
            session.add(queue)
            await session.flush()
        else:
            queue.display_name = definition.display_name
            queue.description = definition.description
            queue.requires_supervisor = definition.requires_supervisor
            queue.max_active_assignments_per_agent = (
                definition.max_active_assignments_per_agent
            )
            queue.is_active = True

        queues_by_name[queue.name] = queue

    return queues_by_name


async def seed_organization(
    session,
    *,
    seed: int,
    tenant_id: uuid.UUID,
) -> SimulationSeedSummary:
    if os.environ.get("SIMULATION_MODE") != "true":
        raise RuntimeError(
            "Simulation seeding refused. Set SIMULATION_MODE=true "
            "environment variable."
        )

    random.seed(seed)

    # 1. Ensure queues are bootstrapped
    logger.info("Bootstrapping simulation queues...")
    queues_by_name = await _ensure_seed_queues(session, tenant_id=tenant_id)
    await session.commit()

    # 2. Seed Users: Admin, Supervisor, 3 Agents
    logger.info("Seeding simulation users...")
    password_hash = hash_password("StrongPassword123!")

    user_defs = [
        ("simulation-admin@example.com", "Sim Admin", UserRole.ADMINISTRATOR),
        ("simulation-supervisor@example.com", "Sim Supervisor", UserRole.SUPERVISOR),
        ("simulation-agent-1@example.com", "Sim Agent One", UserRole.SUPPORT_AGENT),
        ("simulation-agent-2@example.com", "Sim Agent Two", UserRole.SUPPORT_AGENT),
        ("simulation-agent-3@example.com", "Sim Agent Three", UserRole.SUPPORT_AGENT),
    ]

    for email, name, role in user_defs:
        stmt = select(User).where(User.email == email)
        res = await session.execute(stmt)
        existing = res.scalar_one_or_none()
        if not existing:
            user = User(
                email=email,
                hashed_password=password_hash,
                full_name=name,
                role=role,
                identity_kind=UserIdentityKind.STAFF,
                auth_provider=UserAuthProvider.LEGACY_PASSWORD,
                password_login_enabled=True,
                is_active=True,
            )
            session.add(user)

    await session.commit()

    logger.info("Ensuring simulation staff tenant memberships...")
    role_map = {
        UserRole.ADMINISTRATOR: TenantMembershipRole.ADMINISTRATOR,
        UserRole.SUPERVISOR: TenantMembershipRole.SUPERVISOR,
        UserRole.SUPPORT_AGENT: TenantMembershipRole.SUPPORT_AGENT,
    }
    for email, _, role in user_defs:
        tenant_role = role_map.get(role)
        if tenant_role is None:
            continue
        user = (
            await session.execute(select(User).where(User.email == email))
        ).scalar_one()
        membership = (
            await session.execute(
                select(TenantMembership).where(
                    TenantMembership.tenant_id == tenant_id,
                    TenantMembership.user_id == user.id,
                )
            )
        ).scalar_one_or_none()
        if membership is None:
            session.add(
                TenantMembership(
                    tenant_id=tenant_id,
                    user_id=user.id,
                    role=tenant_role,
                    is_active=True,
                )
            )
        else:
            membership.role = tenant_role
            membership.is_active = True

    await session.commit()

    # 2b. Seed assignable staff profiles and queue memberships for simulation actors.
    logger.info("Seeding simulation staff profiles and queue memberships...")
    queues_by_name = await _ensure_seed_queues(session, tenant_id=tenant_id)

    membership_plan: dict[str, list[tuple[str, str]]] = {
        "simulation-supervisor@example.com": [
            (
                "supervisor_review",
                "senior",
            ),
            (
                "refund_review",
                "senior",
            ),
            (
                "returns_team",
                "senior",
            ),
            (
                "shipping_support",
                "senior",
            ),
        ],
        "simulation-agent-1@example.com": [
            (
                "shipping_support",
                "standard",
            ),
            (
                "refund_review",
                "standard",
            ),
            (
                "returns_team",
                "standard",
            ),
        ],
        "simulation-agent-2@example.com": [
            (
                "shipping_support",
                "standard",
            ),
            (
                "refund_review",
                "standard",
            ),
            (
                "returns_team",
                "standard",
            ),
        ],
        "simulation-agent-3@example.com": [
            (
                "shipping_support",
                "standard",
            ),
            (
                "refund_review",
                "standard",
            ),
            (
                "returns_team",
                "standard",
            ),
        ],
    }

    for email, _, role in user_defs:
        if role not in {
            UserRole.SUPPORT_AGENT,
            UserRole.SUPERVISOR,
            UserRole.ADMINISTRATOR,
        }:
            continue

        user = (
            await session.execute(select(User).where(User.email == email))
        ).scalar_one()
        profile = (
            await session.execute(
                select(SupportAgentProfile).where(
                    SupportAgentProfile.tenant_id == tenant_id,
                    SupportAgentProfile.user_id == user.id,
                )
            )
        ).scalar_one_or_none()

        if profile is None:
            profile = SupportAgentProfile(
                tenant_id=tenant_id,
                user_id=user.id,
                availability_status="available",
                is_assignable=True,
                max_active_assignments=10,
                current_shift_started_at=datetime.now(timezone.utc),
            )
            session.add(profile)
            await session.flush()
        else:
            profile.availability_status = "available"
            profile.is_assignable = True
            if profile.max_active_assignments is None:
                profile.max_active_assignments = 10
            if profile.current_shift_started_at is None:
                profile.current_shift_started_at = datetime.now(timezone.utc)

        for queue_name, skill_level in membership_plan.get(email, []):
            queue = queues_by_name.get(queue_name)
            if queue is None:
                continue

            membership = (
                await session.execute(
                    select(AgentQueueMembership).where(
                        AgentQueueMembership.agent_profile_id == profile.id,
                        AgentQueueMembership.queue_id == queue.id,
                    )
                )
            ).scalar_one_or_none()
            if membership is None:
                session.add(
                    AgentQueueMembership(
                        agent_profile_id=profile.id,
                        queue_id=queue.id,
                        skill_level=skill_level,
                        is_active=True,
                    )
                )
            else:
                membership.skill_level = skill_level
                membership.is_active = True

    await session.commit()

    # 3. Seed Knowledge base / Policies
    logger.info("Seeding knowledge base policies...")
    policy_defs = [
        (
            "general-refund-policy",
            "General Refund Policy",
            "Refund eligibility and processing rules.",
            KnowledgeDocumentType.REFUND,
            (
                "Refund Eligibility:\n\n"
                "Customers may request a refund within 30 days of delivery "
                "when the product is unused. All refund requests for orders "
                "exceeding $100 require supervisor approval before processing. "
                "Approved refunds are returned to the original payment method."
            ),
        ),
        (
            "order-cancellation-policy",
            "Order Cancellation Policy",
            "Order cancellation rules and criteria.",
            KnowledgeDocumentType.CANCELLATION,
            (
                "Order Cancellation Policy:\n\n"
                "Customers can cancel an order before fulfillment begins. Once "
                "the order fulfillment status is 'fulfilled' or 'processing', "
                "cancellations are not permitted. "
                "All cancellation recommendations require confirmation of the fulfillment status."
            ),
        ),
        (
            "general-shipping-policy",
            "General Shipping Policy",
            "Shipping tracking and transit guidelines.",
            KnowledgeDocumentType.SHIPPING,
            (
                "Shipping Information:\n\n"
                "Standard shipping takes 3-5 business days. "
                "Tracking numbers are provided once shipment is processed. "
                "If latest_shipment_event is present, a carrier update exists."
            ),
        ),
    ]

    for slug, title, desc, doc_type, content in policy_defs:
        stmt = select(KnowledgeDocument).where(
            KnowledgeDocument.tenant_id == tenant_id,
            KnowledgeDocument.slug == slug,
            KnowledgeDocument.version == 1,
        )
        res = await session.execute(stmt)
        existing = res.scalar_one_or_none()
        if not existing:
            c_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
            doc = KnowledgeDocument(
                tenant_id=tenant_id,
                title=title,
                slug=slug,
                description=desc,
                document_type=doc_type,
                status=KnowledgeDocumentStatus.ACTIVE,
                version=1,
                mime_type="text/plain",
                original_content=content,
                content_hash=c_hash,
                language="en",
                activated_at=datetime.now(timezone.utc),
            )
            session.add(doc)
            await session.flush()

            # Create a matching knowledge chunk
            chunk = KnowledgeChunk(
                document_id=doc.id,
                chunk_index=0,
                heading=title,
                content=content,
                character_count=len(content),
                content_hash=c_hash,
                embedding_model="deterministic-hash-v1",
                embedded_at=datetime.now(timezone.utc),
            )
            session.add(chunk)

    await session.commit()

    # 4. Seed Customers & Orders (25 - 50 requests)
    logger.info("Seeding customers and orders...")
    customer_emails = [
        f"customer-{i}@example.com"
        for i in range(1, 31)
    ]

    for i, email in enumerate(customer_emails, start=1):
        stmt = select(User).where(User.email == email)
        res = await session.execute(stmt)
        cust_user = res.scalar_one_or_none()

        if not cust_user:
            # Create user for customer
            cust_user = User(
                email=email,
                hashed_password=password_hash,
                full_name=f"Customer {i}",
                role=UserRole.CUSTOMER,
                identity_kind=UserIdentityKind.CUSTOMER,
                auth_provider=UserAuthProvider.LEGACY_PASSWORD,
                password_login_enabled=True,
                is_active=True,
            )
            session.add(cust_user)
            await session.flush()

        await _ensure_tenant_membership(
            session,
            tenant_id=tenant_id,
            user=cust_user,
            role=UserRole.CUSTOMER,
        )

        stmt_cust = select(Customer).where(
            Customer.tenant_id == tenant_id,
            Customer.user_id == cust_user.id,
        )
        res_cust = await session.execute(stmt_cust)
        customer = res_cust.scalar_one_or_none()

        if not customer:
            customer = Customer(
                tenant_id=tenant_id,
                user_id=cust_user.id,
                external_customer_id=f"EXT-CUST-{1000 + i}",
                phone=f"+1555555{i:04d}",
            )
            session.add(customer)
            await session.flush()

        # Seed order for this customer
        order_num = f"ORD-{1000 + i}"
        stmt = select(Order).where(
            Order.tenant_id == tenant_id,
            Order.order_number == order_num,
        )
        res = await session.execute(stmt)
        existing_order = res.scalar_one_or_none()

        if not existing_order:
            # Randomly mix fulfillment status
            f_status = random.choice([
                FulfillmentStatus.UNFULFILLED,
                FulfillmentStatus.PROCESSING,
                FulfillmentStatus.FULFILLED,
            ])
            p_status = random.choice([
                PaymentStatus.PENDING,
                PaymentStatus.PAID,
            ])

            order = Order(
                tenant_id=tenant_id,
                customer_id=customer.id,
                order_number=order_num,
                status=(
                    OrderStatus.DELIVERED
                    if p_status == PaymentStatus.PAID
                    else OrderStatus.PENDING
                ),
                fulfillment_status=f_status,
                payment_status=p_status,
                total_amount=Decimal(random.randint(20, 150)),
            )
            session.add(order)
            await session.flush()

            # Seed Order Item
            unit_val = order.total_amount
            item = OrderItem(
                order_id=order.id,
                sku=f"SKU-{random.randint(100, 999)}",
                product_name=f"Product Item {i}",
                quantity=1,
                unit_price=unit_val,
                total_price=unit_val,
            )
            session.add(item)

    # 5. Seed active assigned tickets for simulation-agent-1@example.com so agent inbox is populated
    logger.info("Seeding assigned tickets for Sim Agent One...")
    from app.models.ticket import Ticket
    from app.schemas.support import SupportRequestChannel, SupportRequestCreate
    from app.services.support_request import SupportRequestService

    demo_requests = [
        (
            "customer-1@example.com",
            "ORD-1001",
            "Where is my order ORD-1001?",
            (
                "Hi, I placed order ORD-1001 3 days ago. Could you please "
                "provide a tracking update?"
            ),
        ),
        (
            "customer-2@example.com",
            "ORD-1002",
            "Request to update shipping address for ORD-1002",
            (
                "Hello support team, I need to update my delivery address "
                "before package ships out."
            ),
        ),
        (
            "customer-3@example.com",
            "ORD-1003",
            "Order status inquiry for ORD-1003",
            (
                "Can you check if order ORD-1003 has left the warehouse yet? "
                "Thank you!"
            ),
        ),
    ]

    agent1_user = (
        await session.execute(
            select(User).where(
                User.email == "simulation-agent-1@example.com"
            )
        )
    ).scalar_one_or_none()
    if agent1_user:
        for email, ord_num, subj, msg in demo_requests:
            req_dto = SupportRequestCreate(
                customer_email=email,
                order_number=ord_num,
                subject=subj,
                message=msg,
                channel=SupportRequestChannel.WEB,
            )
            res = await SupportRequestService(session).submit_request(
                payload=req_dto,
                idempotency_key=(
                    f"seed-agent-ticket-{tenant_id}-{ord_num}"
                ),
                tenant_id=tenant_id,
            )
            if agent1_user:
                ticket_obj = (
                    await session.execute(
                        select(Ticket).where(
                            Ticket.id == res.ticket_id,
                            Ticket.tenant_id == tenant_id,
                        )
                    )
                ).scalar_one_or_none()
                if ticket_obj:
                    ticket_obj.assigned_to_id = agent1_user.id
                    session.add(ticket_obj)

    await session.commit()
    logger.info("Deterministic simulation seeding finished successfully.")

    tenant = await session.get(Tenant, tenant_id)
    if tenant is None:
        raise ValueError(f"Tenant {tenant_id} was not found after seeding.")

    staff_count = len(user_defs)
    queue_count = len(queues_by_name)
    knowledge_document_count = (
        await session.execute(
            select(KnowledgeDocument.id).where(
                KnowledgeDocument.tenant_id == tenant_id,
                KnowledgeDocument.slug.in_(
                    tuple(
                        slug
                        for slug, *_ in policy_defs
                    )
                ),
                KnowledgeDocument.version == 1,
            )
        )
    ).scalars().all()
    customer_count = (
        await session.execute(
            select(Customer.id).where(
                Customer.tenant_id == tenant_id,
                Customer.external_customer_id.in_(
                    tuple(
                        f"EXT-CUST-{1000 + i}"
                        for i in range(1, 31)
                    )
                ),
            )
        )
    ).scalars().all()
    order_count = (
        await session.execute(
            select(Order.id).where(
                Order.tenant_id == tenant_id,
                Order.order_number.in_(
                    tuple(
                        f"ORD-{1000 + i}"
                        for i in range(1, 31)
                    )
                ),
            )
        )
    ).scalars().all()
    demo_conversation_count = (
        await session.execute(
            select(Ticket.id).where(
                Ticket.tenant_id == tenant_id,
                Ticket.subject.in_(
                    tuple(
                        subj
                        for _, _, subj, _ in demo_requests
                    )
                ),
            )
        )
    ).scalars().all()

    return SimulationSeedSummary(
        tenant_name=tenant.name,
        tenant_slug=tenant.slug,
        tenant_id=tenant.id,
        staff_count=staff_count,
        queue_count=queue_count,
        knowledge_document_count=len(knowledge_document_count),
        customer_count=len(customer_count),
        order_count=len(order_count),
        demo_conversation_count=len(demo_conversation_count),
    )


async def main() -> None:
    parser = argparse.ArgumentParser(description="Seed deterministic simulation data.")
    parser.add_argument("--seed", type=int, default=2026, help="Random seed for deterministic generation.")
    parser.add_argument(
        "--tenant",
        dest="tenant_slug",
        help="Existing tenant slug to seed. Defaults to the legacy tenant.",
    )
    args = parser.parse_args()

    if os.environ.get("SIMULATION_MODE") != "true":
        logger.error("Destructive simulation seeding refused. Set SIMULATION_MODE=true environment variable.")
        sys.exit(1)

    async with AsyncSessionLocal() as session:
        try:
            tenant = await resolve_seed_tenant(session, args.tenant_slug)
            summary = await seed_organization(
                session,
                seed=args.seed,
                tenant_id=tenant.id,
            )
        except (RuntimeError, ValueError) as exc:
            logger.error("%s", exc)
            sys.exit(1)

    print(
        "\n".join(
            [
                "Simulation seed completed",
                "",
                "Workspace:",
                summary.tenant_name,
                f"slug: {summary.tenant_slug}",
                f"tenant_id: {summary.tenant_id}",
                "",
                f"Staff: {summary.staff_count}",
                f"Queues: {summary.queue_count}",
                f"Knowledge documents: {summary.knowledge_document_count}",
                f"Customers: {summary.customer_count}",
                f"Orders: {summary.order_count}",
                f"Demo conversations: {summary.demo_conversation_count}",
            ]
        )
    )


if __name__ == "__main__":
    asyncio.run(main())
