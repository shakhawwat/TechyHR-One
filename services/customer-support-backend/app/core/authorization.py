from typing import Annotated

from fastapi import Depends, HTTPException, status

from app.core.dependencies import get_current_user
from app.models.customer import Customer
from app.models.tenant import TenantMembershipRole
from app.models.ticket import Ticket
from app.models.user import User


def authorization_exception(
    detail: str = "You do not have permission to perform this action.",
) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail=detail,
    )


def ensure_customer_read_access(
    current_user: User,
    customer: Customer,
    *,
    role: TenantMembershipRole,
) -> None:
    if role != TenantMembershipRole.CUSTOMER:
        return

    if (
        role == TenantMembershipRole.CUSTOMER
        and customer.user_id == current_user.id
    ):
        return

    raise authorization_exception(
        "You do not have permission to access this customer.",
    )


def ensure_ticket_create_access(
    current_user: User,
    customer: Customer,
    *,
    role: TenantMembershipRole,
) -> None:
    if role in {
        TenantMembershipRole.SUPERVISOR,
        TenantMembershipRole.ADMINISTRATOR,
    }:
        return

    if (
        role == TenantMembershipRole.CUSTOMER
        and customer.user_id == current_user.id
    ):
        return

    raise authorization_exception(
        "You do not have permission to create a ticket "
        "for this customer.",
    )


def ensure_ticket_read_access(
    current_user: User,
    customer: Customer,
    *,
    role: TenantMembershipRole,
) -> None:
    ensure_customer_read_access(
        current_user,
        customer,
        role=role,
    )


def ensure_ticket_update_access(
    current_user: User,
    ticket: Ticket,
    *,
    role: TenantMembershipRole,
    assigning_ticket: bool,
) -> None:
    if role in {
        TenantMembershipRole.SUPERVISOR,
        TenantMembershipRole.ADMINISTRATOR,
    }:
        return

    if role == TenantMembershipRole.SUPPORT_AGENT:
        if assigning_ticket:
            raise authorization_exception(
                "Only a supervisor or administrator can assign tickets.",
            )

        if ticket.assigned_to_id != current_user.id:
            raise authorization_exception(
                "Support agents can update only tickets assigned to them.",
            )

        return

    raise authorization_exception(
        "Customers cannot update ticket workflow fields.",
    )


def ensure_support_message_access(
    current_user: User,
    ticket: Ticket,
    *,
    role: TenantMembershipRole,
) -> None:
    if role in {
        TenantMembershipRole.SUPERVISOR,
        TenantMembershipRole.ADMINISTRATOR,
    }:
        return

    if (
        role == TenantMembershipRole.SUPPORT_AGENT
        and ticket.assigned_to_id == current_user.id
    ):
        return

    raise authorization_exception(
        "Support agents can reply only to tickets assigned to them.",
    )


AuthenticatedUser = Annotated[
    User,
    Depends(get_current_user),
]
