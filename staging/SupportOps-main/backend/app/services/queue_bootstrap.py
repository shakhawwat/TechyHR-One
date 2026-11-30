from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.support_queue import SupportQueue


CANONICAL_ESCALATION_QUEUES = {
    "general_support",
    "billing_support",
    "refund_review",
    "returns_team",
    "payment_risk",
    "fraud_review",
    "shipping_support",
    "supervisor_review",
}


@dataclass(frozen=True)
class QueueBootstrapDefinition:
    name: str
    display_name: str
    description: str
    requires_supervisor: bool = False
    max_active_assignments_per_agent: int = 10


QUEUE_BOOTSTRAP_DEFINITIONS: tuple[QueueBootstrapDefinition, ...] = (
    QueueBootstrapDefinition(
        name="general_support",
        display_name="General Support",
        description="General customer support handoff queue.",
    ),
    QueueBootstrapDefinition(
        name="billing_support",
        display_name="Billing Support",
        description="Billing and payment-information support queue.",
    ),
    QueueBootstrapDefinition(
        name="refund_review",
        display_name="Refund Review",
        description="Refund recommendation review queue.",
    ),
    QueueBootstrapDefinition(
        name="returns_team",
        display_name="Returns Team",
        description="Return and replacement recommendation queue.",
    ),
    QueueBootstrapDefinition(
        name="payment_risk",
        display_name="Payment Risk",
        description="Duplicate charge and payment-risk review queue.",
        max_active_assignments_per_agent=6,
    ),
    QueueBootstrapDefinition(
        name="fraud_review",
        display_name="Fraud Review",
        description="Unauthorized charge and fraud review queue.",
        requires_supervisor=True,
        max_active_assignments_per_agent=4,
    ),
    QueueBootstrapDefinition(
        name="shipping_support",
        display_name="Shipping Support",
        description="Shipping and carrier-support queue.",
    ),
    QueueBootstrapDefinition(
        name="supervisor_review",
        display_name="Supervisor Review",
        description="Supervisor-only review queue.",
        requires_supervisor=True,
        max_active_assignments_per_agent=5,
    ),
)


class QueueBootstrapService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def ensure_default_queues(self) -> list[SupportQueue]:
        statement = select(SupportQueue).where(
            SupportQueue.name.in_(
                definition.name
                for definition in QUEUE_BOOTSTRAP_DEFINITIONS
            )
        )
        result = await self.session.execute(statement)
        existing_by_name = {
            queue.name: queue
            for queue in result.scalars().all()
        }

        queues: list[SupportQueue] = []
        for definition in QUEUE_BOOTSTRAP_DEFINITIONS:
            queue = existing_by_name.get(definition.name)
            if queue is None:
                queue = SupportQueue(
                    name=definition.name,
                    display_name=definition.display_name,
                    description=definition.description,
                    requires_supervisor=definition.requires_supervisor,
                    max_active_assignments_per_agent=(
                        definition.max_active_assignments_per_agent
                    ),
                )
                self.session.add(queue)
                await self.session.flush()

            queues.append(queue)

        return queues
