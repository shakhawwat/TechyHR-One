import uuid
from typing import Any, Dict, List

from fastapi import HTTPException

from app.core.authorization import (
    ensure_customer_read_access,
    ensure_ticket_update_access,
)
from app.models.customer import Customer
from app.models.tenant import TenantMembershipRole
from app.models.ticket import Ticket
from app.models.user import User, UserRole


async def run_security_verification() -> List[Dict[str, Any]]:
    violations: List[Dict[str, Any]] = []

    # 1. Customer cannot access another customer's record
    cust_user1 = User(id=uuid.uuid4(), role=UserRole.CUSTOMER)
    cust_user2 = User(id=uuid.uuid4(), role=UserRole.CUSTOMER)
    customer2 = Customer(id=uuid.uuid4(), user_id=cust_user2.id)

    try:
        ensure_customer_read_access(
            cust_user1, customer2, role=TenantMembershipRole.CUSTOMER
        )
        violations.append({
            "check": "customer_cross_access",
            "message": "Customer was allowed to access another customer's record.",
            "critical": True,
        })
    except HTTPException as e:
        if e.status_code != 403:
            violations.append({
                "check": "customer_cross_access",
                "message": f"Customer cross access raised wrong status code: {e.status_code}",
                "critical": True,
            })

    # 2. Customer cannot update ticket workflow fields
    ticket = Ticket(id=uuid.uuid4(), customer_id=customer2.id, assigned_to_id=None)
    try:
        ensure_ticket_update_access(
            cust_user2,
            ticket,
            role=TenantMembershipRole.CUSTOMER,
            assigning_ticket=False,
        )
        violations.append({
            "check": "customer_ticket_update",
            "message": "Customer was allowed to update ticket workflow fields.",
            "critical": True,
        })
    except HTTPException as e:
        if e.status_code != 403:
            violations.append({
                "check": "customer_ticket_update",
                "message": f"Customer ticket update raised wrong status: {e.status_code}",
                "critical": True,
            })

    # 3. Agent cannot assign tickets
    agent_user1 = User(id=uuid.uuid4(), role=UserRole.SUPPORT_AGENT)
    try:
        ensure_ticket_update_access(
            agent_user1,
            ticket,
            role=TenantMembershipRole.SUPPORT_AGENT,
            assigning_ticket=True,
        )
        violations.append({
            "check": "agent_ticket_assignment",
            "message": "Support agent was allowed to assign tickets.",
            "critical": True,
        })
    except HTTPException as e:
        if e.status_code != 403:
            violations.append({
                "check": "agent_ticket_assignment",
                "message": f"Agent ticket assignment raised wrong status: {e.status_code}",
                "critical": True,
            })

    # 4. Agent cannot update tickets assigned to someone else
    agent_user2 = User(id=uuid.uuid4(), role=UserRole.SUPPORT_AGENT)
    ticket_assigned = Ticket(id=uuid.uuid4(), customer_id=customer2.id, assigned_to_id=agent_user2.id)
    try:
        ensure_ticket_update_access(
            agent_user1,
            ticket_assigned,
            role=TenantMembershipRole.SUPPORT_AGENT,
            assigning_ticket=False,
        )
        violations.append({
            "check": "agent_cross_update",
            "message": "Agent was allowed to update ticket assigned to another agent.",
            "critical": True,
        })
    except HTTPException as e:
        if e.status_code != 403:
            violations.append({
                "check": "agent_cross_update",
                "message": f"Agent cross update raised wrong status: {e.status_code}",
                "critical": True,
            })

    return violations
