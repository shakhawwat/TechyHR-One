from uuid import UUID

from fastapi.testclient import TestClient

from app.core.database import AsyncSessionLocal
from app.models.conversation import Conversation
from app.models.customer import Customer
from app.models.ticket import Ticket
from app.models.user import User
from app.services.customer_portal_claim import CustomerPortalClaimService


async def _create_customer_portal_claim_token(
    *,
    customer_id: str,
    ticket_id: str,
    conversation_id: str,
) -> str:
    async with AsyncSessionLocal() as session:
        customer = await session.get(Customer, UUID(customer_id))
        ticket = await session.get(Ticket, UUID(ticket_id))
        conversation = await session.get(Conversation, UUID(conversation_id))
        assert customer is not None
        assert ticket is not None
        assert conversation is not None
        user = await session.get(User, customer.user_id)
        assert user is not None
        _, token = await CustomerPortalClaimService(session).create_claim(
            user=user,
            customer=customer,
            ticket=ticket,
            conversation=conversation,
        )
        await session.commit()
        return token


def customer_portal_access_token(
    client: TestClient,
    *,
    customer_id: str,
    ticket_id: str,
    conversation_id: str,
) -> str:
    claim_token = client.portal.call(
        _create_customer_portal_claim_token,
        customer_id=customer_id,
        ticket_id=ticket_id,
        conversation_id=conversation_id,
    )
    response = client.post(
        "/customer/portal/claims/exchange",
        json={"token": claim_token},
    )
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def customer_portal_headers(
    client: TestClient,
    *,
    customer_id: str,
    ticket_id: str,
    conversation_id: str,
) -> dict[str, str]:
    return {
        "Authorization": (
            "Bearer "
            + customer_portal_access_token(
                client,
                customer_id=customer_id,
                ticket_id=ticket_id,
                conversation_id=conversation_id,
            )
        ),
    }
