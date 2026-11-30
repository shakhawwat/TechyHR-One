from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.core.authorization import (
    ensure_customer_read_access,
    ensure_support_message_access,
    ensure_ticket_update_access,
)
from app.models.customer import Customer
from app.models.tenant import TenantMembershipRole
from app.models.ticket import Ticket
from app.models.user import User, UserRole


def _user(*, role: UserRole) -> User:
    return User(
        id=uuid4(),
        email=f"{uuid4()}@example.com",
        hashed_password="not-used",
        full_name="Tenant Role Test",
        role=role,
        is_active=True,
    )


def test_global_admin_does_not_override_tenant_agent_assignment_scope() -> None:
    actor = _user(role=UserRole.ADMINISTRATOR)
    ticket = Ticket(id=uuid4(), assigned_to_id=uuid4())

    with pytest.raises(HTTPException) as exc_info:
        ensure_ticket_update_access(
            actor,
            ticket,
            role=TenantMembershipRole.SUPPORT_AGENT,
            assigning_ticket=False,
        )

    assert exc_info.value.status_code == 403


def test_tenant_supervisor_authority_does_not_depend_on_global_customer_role() -> None:
    actor = _user(role=UserRole.CUSTOMER)
    ticket = Ticket(id=uuid4(), assigned_to_id=uuid4())

    ensure_ticket_update_access(
        actor,
        ticket,
        role=TenantMembershipRole.SUPERVISOR,
        assigning_ticket=True,
    )
    ensure_support_message_access(
        actor,
        ticket,
        role=TenantMembershipRole.SUPERVISOR,
    )


def test_tenant_customer_cannot_read_another_customer_despite_global_admin() -> None:
    actor = _user(role=UserRole.ADMINISTRATOR)
    customer = Customer(id=uuid4(), user_id=uuid4(), tenant_id=uuid4())

    with pytest.raises(HTTPException) as exc_info:
        ensure_customer_read_access(
            actor,
            customer,
            role=TenantMembershipRole.CUSTOMER,
        )

    assert exc_info.value.status_code == 403
