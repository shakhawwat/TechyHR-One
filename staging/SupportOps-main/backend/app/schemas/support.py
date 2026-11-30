from datetime import datetime
from enum import Enum
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.ticket import TicketCategory, TicketStatus


class SupportRequestChannel(str, Enum):
    WEB = "web"
    EMAIL = "email"


class IntakeMessageCreate(BaseModel):
    sender: str  # "assistant" or "customer"
    text: str
    timestamp: str | None = None
    attachments: list[dict] = Field(default_factory=list)



class SupportRequestCreate(BaseModel):
    customer_email: str = Field(min_length=1, max_length=320)
    customer_name: str | None = Field(
        default=None,
        max_length=255,
    )
    order_number: str | None = Field(
        default=None,
        min_length=3,
        max_length=100,
    )
    subject: str = Field(
        min_length=3,
        max_length=255,
    )
    category: TicketCategory = TicketCategory.GENERAL
    message: str = Field(
        min_length=1,
        max_length=20_000,
    )
    channel: SupportRequestChannel = SupportRequestChannel.WEB
    phone: str | None = Field(
        default=None,
        max_length=32,
    )
    external_customer_reference: str | None = Field(
        default=None,
        max_length=100,
    )
    metadata: dict[str, object] = Field(default_factory=dict)
    client_request_id: str | None = Field(
        default=None,
        min_length=8,
        max_length=200,
    )
    intake_messages: list[IntakeMessageCreate] | None = None



class SupportRequestRead(BaseModel):
    customer_id: UUID
    order_id: UUID | None
    conversation_id: UUID
    message_id: UUID
    ticket_id: UUID
    ticket_number: str
    agent_run_id: UUID | None
    ticket_status: TicketStatus
    workflow_status: str
    portal_claim_token: str
    portal_claim_expires_at: datetime
    portal_url: str


SupportIntakeAction = Literal[
    "REQUEST_ISSUE_DESCRIPTION",
    "REQUEST_ORDER_ID",
    "REQUEST_EMAIL_AND_PRODUCT",
    "REQUEST_EMAIL_CORRECTION",
    "REQUEST_APPROXIMATE_PURCHASE_DATE",
    "CONFIRM_VERIFIED_ORDER",
    "HUMAN_HANDOFF",
]


class SupportIntakeEvaluateRequest(BaseModel):
    issue_description: str | None = Field(default=None, max_length=20_000)
    order_number: str | None = Field(default=None, max_length=100)
    order_id_unavailable: bool = False
    email: str | None = Field(default=None, max_length=320)
    product_name: str | None = Field(default=None, max_length=255)
    product_model: str | None = Field(default=None, max_length=100)
    approximate_purchase_date: str | None = Field(default=None, max_length=100)
    requested_resolution: str | None = Field(default=None, max_length=500)
    verification_attempts: int = Field(default=0, ge=0, le=20)
    asked_fields: list[str] = Field(default_factory=list)


class SupportIntakeEvaluateRead(BaseModel):
    customer_identity: dict[str, object] = Field(default_factory=dict)
    customer_verification_status: str
    email_validation_status: str
    order_verification_status: str
    alternative_order_evidence: dict[str, object] = Field(default_factory=dict)
    known_fields: dict[str, object] = Field(default_factory=dict)
    missing_fields: list[str] = Field(default_factory=list)
    verified_fields: dict[str, object] = Field(default_factory=dict)
    unverified_fields: dict[str, object] = Field(default_factory=dict)
    verification_attempts: int
    next_required_action: SupportIntakeAction
    customer_safe_message: str
    internal_reason: str | None = None
    order: dict[str, object] | None = None
