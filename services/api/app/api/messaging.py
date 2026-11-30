import json
import hmac
import logging
import re
from datetime import datetime
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import TenantRequestContext, get_tenant_context
from app.core.config import Settings, get_settings
from app.db.session import get_session
from app.messaging.service import customer_window_is_open, process_whatsapp_webhook
from app.messaging.whatsapp import (
    WhatsAppAPIError,
    WhatsAppCloudClient,
    WhatsAppConfigurationError,
    WebhookSignatureStatus,
    diagnose_webhook_signature,
)

router = APIRouter(tags=["messaging"])
security_logger = logging.getLogger("techyhr.security")


class ConversationView(BaseModel):
    id: UUID
    channel: str
    status: str
    assigned_agent_id: UUID | None
    ai_paused: bool = False
    ai_pause_reason_code: str | None = None
    summary: str | None = None
    summary_version: int = 0
    external_participant_id: str | None = None
    last_message_at: datetime
    created_at: datetime


class MessageView(BaseModel):
    id: UUID
    direction: str
    message_type: str
    body: str | None
    delivery_status: str
    occurred_at: datetime


class AIReplyDraftView(BaseModel):
    id: UUID
    incoming_message_id: UUID
    draft_body: str
    detected_language: str
    intent: str
    approval_status: str
    decision: str
    reason_code: str
    model_calls: int
    provider: str | None
    model: str | None
    prompt_tokens: int | None
    completion_tokens: int | None
    total_tokens: int | None
    latency_ms: int | None
    estimated_cost_usd: float | None
    created_at: datetime


class SendMessageRequest(BaseModel):
    client_message_id: str = Field(min_length=8, max_length=255)
    message_type: str = Field(pattern="^(text|template)$")
    body: str | None = Field(default=None, min_length=1, max_length=4096)
    template_name: str | None = Field(default=None, max_length=512)
    template_language: str | None = Field(default=None, max_length=35)

    @model_validator(mode="after")
    def validate_content(self) -> "SendMessageRequest":
        if self.message_type == "text" and not self.body:
            raise ValueError("Text messages require body")
        if self.message_type == "template":
            if not self.template_name or not self.template_language:
                raise ValueError("Template messages require name and language")
            if not re.fullmatch(r"[a-z0-9_]+", self.template_name):
                raise ValueError("Template name is invalid")
        return self


class AssignmentRequest(BaseModel):
    agent_user_id: UUID


class StatusRequest(BaseModel):
    status: str = Field(pattern="^(open|pending|resolved|closed)$")


class InitiateWhatsAppConversationRequest(BaseModel):
    recipient: str = Field(pattern=r"^[0-9]{6,20}$")
    confirmed_allowlisted_opted_in_test_recipient: bool

    @model_validator(mode="after")
    def require_test_recipient_confirmation(self) -> "InitiateWhatsAppConversationRequest":
        if not self.confirmed_allowlisted_opted_in_test_recipient:
            raise ValueError("Allowlisted opted-in test recipient confirmation is required")
        return self


class InitiatedConversationView(BaseModel):
    conversation_id: UUID
    created: bool


def get_whatsapp_client(settings: Settings = Depends(get_settings)) -> WhatsAppCloudClient:
    return WhatsAppCloudClient(settings)


async def _conversation(context: TenantRequestContext, conversation_id: UUID):
    row = (
        await context.session.execute(
            text("""
                SELECT conversation.id, conversation.channel_account_id,
                       conversation.external_participant_id, conversation.status,
                       conversation.assigned_agent_id, conversation.last_customer_message_at,
                       account.external_account_id
                FROM customer_conversations AS conversation
                JOIN messaging_channel_accounts AS account
                  ON account.tenant_id=conversation.tenant_id
                 AND account.id=conversation.channel_account_id
                WHERE conversation.id=:id
            """),
            {"id": conversation_id},
        )
    ).mappings().one_or_none()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation not found")
    return row


def _require_admin(context: TenantRequestContext) -> None:
    if context.role != "tenant_admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Tenant administrator required")


def _require_assigned_or_admin(context: TenantRequestContext, assigned_agent_id: UUID | None) -> None:
    if context.role != "tenant_admin" and assigned_agent_id != context.identity.user_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Conversation assignment required")


@router.get("/tenants/{tenant_id}/messaging/conversations", response_model=list[ConversationView])
async def list_conversations(
    context: TenantRequestContext = Depends(get_tenant_context),
) -> list[ConversationView]:
    rows = (
        await context.session.execute(
            text("""
                SELECT id, channel, status, assigned_agent_id, ai_paused, ai_pause_reason_code,
                       summary, summary_version, external_participant_id, last_message_at, created_at
                FROM customer_conversations ORDER BY last_message_at DESC LIMIT 100
            """)
        )
    ).mappings()
    return [ConversationView(**row) for row in rows]


@router.get(
    "/tenants/{tenant_id}/messaging/conversations/{conversation_id}/ai-drafts",
    response_model=list[AIReplyDraftView],
)
async def list_ai_reply_drafts(
    conversation_id: UUID,
    context: TenantRequestContext = Depends(get_tenant_context),
) -> list[AIReplyDraftView]:
    conversation = await _conversation(context, conversation_id)
    _require_assigned_or_admin(context, conversation["assigned_agent_id"])
    rows = (
        await context.session.execute(
            text("""
                SELECT draft.id, draft.incoming_message_id, draft.draft_body,
                       draft.detected_language, draft.intent, draft.approval_status,
                       decision.decision, decision.reason_code, decision.model_calls,
                       decision.provider, decision.model, decision.prompt_tokens,
                       decision.completion_tokens, decision.total_tokens,
                       decision.latency_ms, decision.estimated_cost_usd,
                       draft.created_at
                FROM ai_reply_drafts AS draft
                JOIN ai_agent_decisions AS decision
                  ON decision.tenant_id=draft.tenant_id
                 AND decision.job_id=draft.job_id
                WHERE draft.conversation_id=:conversation
                ORDER BY draft.created_at DESC
                LIMIT 100
            """),
            {"conversation": conversation_id},
        )
    ).mappings()
    return [AIReplyDraftView(**row) for row in rows]


@router.post(
    "/tenants/{tenant_id}/messaging/conversations/initiate-whatsapp-test",
    response_model=InitiatedConversationView,
)
async def initiate_whatsapp_test_conversation(
    payload: InitiateWhatsAppConversationRequest,
    context: TenantRequestContext = Depends(get_tenant_context),
    settings: Settings = Depends(get_settings),
) -> InitiatedConversationView:
    _require_admin(context)
    if settings.environment == "production":
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Test conversation initiation is disabled in production",
        )
    phone_number_id = settings.whatsapp_phone_number_id
    if not phone_number_id:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "WhatsApp channel is not configured")
    channel_account_id = await context.session.scalar(
        text("""
            SELECT id FROM messaging_channel_accounts
            WHERE tenant_id=:tenant AND channel='whatsapp'
              AND external_account_id=:external_account
        """),
        {"tenant": context.tenant_id, "external_account": phone_number_id},
    )
    if channel_account_id is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "WhatsApp channel mapping mismatch")

    conversation_id = uuid4()
    inserted = await context.session.scalar(
        text("""
            INSERT INTO customer_conversations
              (id, tenant_id, channel_account_id, channel, external_participant_id,
               status, last_message_at, updated_at)
            VALUES (:id, :tenant, :account, 'whatsapp', :recipient,
                    'open', now(), now())
            ON CONFLICT (tenant_id, channel_account_id, external_participant_id)
            DO NOTHING RETURNING id
        """),
        {
            "id": conversation_id,
            "tenant": context.tenant_id,
            "account": channel_account_id,
            "recipient": payload.recipient,
        },
    )
    created = inserted is not None
    if not created:
        existing = await context.session.scalar(
            text("""
                SELECT id FROM customer_conversations
                WHERE tenant_id=:tenant AND channel_account_id=:account
                  AND external_participant_id=:recipient
            """),
            {
                "tenant": context.tenant_id,
                "account": channel_account_id,
                "recipient": payload.recipient,
            },
        )
        if existing is None:
            raise HTTPException(status.HTTP_409_CONFLICT, "Conversation creation conflict")
        conversation_id = existing
    else:
        await context.session.execute(
            text("""
                INSERT INTO audit_events
                  (id, tenant_id, actor_reference, action_type, resource_type,
                   resource_id, outcome, sanitized_metadata)
                VALUES (:id, :tenant, :actor,
                        'development.whatsapp_test_conversation.initiated',
                        'customer_conversation', :resource, 'succeeded',
                        CAST(:metadata AS jsonb))
            """),
            {
                "id": uuid4(),
                "tenant": context.tenant_id,
                "actor": str(context.identity.user_id),
                "resource": str(conversation_id),
                "metadata": json.dumps({
                    "channel": "whatsapp",
                    "allowlisted_opted_in_test_recipient_confirmed": True,
                }),
            },
        )
    return InitiatedConversationView(conversation_id=conversation_id, created=created)


@router.get(
    "/tenants/{tenant_id}/messaging/conversations/{conversation_id}/messages",
    response_model=list[MessageView],
)
async def view_messages(
    conversation_id: UUID,
    context: TenantRequestContext = Depends(get_tenant_context),
) -> list[MessageView]:
    await _conversation(context, conversation_id)
    rows = (
        await context.session.execute(
            text("""
                SELECT id, direction, message_type, body, delivery_status, occurred_at
                FROM conversation_messages WHERE conversation_id=:conversation
                ORDER BY occurred_at, created_at LIMIT 500
            """),
            {"conversation": conversation_id},
        )
    ).mappings()
    return [MessageView(**row) for row in rows]


@router.post(
    "/tenants/{tenant_id}/messaging/conversations/{conversation_id}/messages",
    response_model=MessageView,
    status_code=status.HTTP_201_CREATED,
)
async def send_message(
    conversation_id: UUID,
    payload: SendMessageRequest,
    context: TenantRequestContext = Depends(get_tenant_context),
    client: WhatsAppCloudClient = Depends(get_whatsapp_client),
) -> MessageView:
    conversation = await _conversation(context, conversation_id)
    _require_assigned_or_admin(context, conversation["assigned_agent_id"])
    if payload.message_type == "text" and not customer_window_is_open(
        conversation["last_customer_message_at"]
    ):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Customer-service window is closed; an approved template is required",
        )
    if conversation["external_account_id"] != client.settings.whatsapp_phone_number_id:
        raise HTTPException(status.HTTP_409_CONFLICT, "WhatsApp channel mapping mismatch")
    try:
        client.validate_configuration()
    except WhatsAppConfigurationError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc
    existing = (
        await context.session.execute(
            text("""
                SELECT id, direction, message_type, body, delivery_status, occurred_at
                FROM conversation_messages WHERE client_message_id=:client_id
            """),
            {"client_id": payload.client_message_id},
        )
    ).mappings().one_or_none()
    if existing:
        return MessageView(**existing)
    message_id = uuid4()
    queued = (
        await context.session.execute(
            text("""
                INSERT INTO conversation_messages
                  (id, tenant_id, conversation_id, direction, message_type, body,
                   client_message_id, delivery_status, occurred_at)
                VALUES (:id, :tenant, :conversation, 'outgoing', :type, :body,
                        :client, 'queued', now())
                RETURNING id, direction, message_type, body, delivery_status, occurred_at
            """),
            {"id": message_id, "tenant": context.tenant_id,
             "conversation": conversation_id, "type": payload.message_type,
             "body": payload.body, "client": payload.client_message_id},
        )
    ).mappings().one()
    try:
        sent = await client.send(
            recipient=conversation["external_participant_id"],
            message_type=payload.message_type,
            body=payload.body,
            template_name=payload.template_name,
            template_language=payload.template_language,
        )
    except WhatsAppAPIError as exc:
        delivery_status = "failed" if exc.message_acceptance == "rejected" else "queued"
        safe_error_code = (
            f"meta_{exc.provider_code}"
            if exc.provider_code is not None
            else exc.category
        )[:64]
        await context.session.execute(
            text("""
                UPDATE conversation_messages
                SET delivery_status=:delivery_status, error_code=:error_code
                WHERE id=:id
            """),
            {"delivery_status": delivery_status, "error_code": safe_error_code,
             "id": message_id},
        )
        security_logger.warning(
            "whatsapp_send_failed category=%s provider_status=%s provider_code=%s "
            "provider_subcode=%s response_received=%s acceptance=%s",
            exc.category,
            exc.status_code,
            exc.provider_code,
            exc.provider_subcode,
            exc.response_received,
            exc.message_acceptance,
        )
        return JSONResponse(
            status_code=status.HTTP_502_BAD_GATEWAY,
            content={
                "detail": "WhatsApp send failed",
                "category": exc.category,
                "provider_status": exc.status_code,
                "provider_code": exc.provider_code,
                "provider_subcode": exc.provider_subcode,
                "response_received": exc.response_received,
                "message_acceptance": exc.message_acceptance,
                "delivery_status": delivery_status,
            },
        )
    row = (
        await context.session.execute(
            text("""
                UPDATE conversation_messages
                SET provider_message_id=:provider, delivery_status='sent'
                WHERE id=:id
                RETURNING id, direction, message_type, body, delivery_status, occurred_at
            """),
            {"id": message_id, "provider": sent.provider_message_id},
        )
    ).mappings().one()
    await context.session.execute(
        text("UPDATE customer_conversations SET last_message_at=now(), updated_at=now() WHERE id=:id"),
        {"id": conversation_id},
    )
    return MessageView(**row)


@router.post("/tenants/{tenant_id}/messaging/conversations/{conversation_id}/assign")
async def assign_agent(
    conversation_id: UUID,
    payload: AssignmentRequest,
    context: TenantRequestContext = Depends(get_tenant_context),
) -> dict[str, str]:
    _require_admin(context)
    await _conversation(context, conversation_id)
    active = await context.session.scalar(
        text("SELECT 1 FROM tenant_memberships WHERE user_id=:user AND status='active'"),
        {"user": payload.agent_user_id},
    )
    if active is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Agent is not active")
    await context.session.execute(
        text("""
            UPDATE customer_conversations
            SET assigned_agent_id=:agent,ai_paused=true,
                ai_pause_reason_code='agent_assigned',updated_at=now()
            WHERE id=:id
        """),
        {"agent": payload.agent_user_id, "id": conversation_id},
    )
    await context.session.execute(
        text("""
            INSERT INTO audit_events
              (id,tenant_id,actor_reference,action_type,resource_type,resource_id,
               outcome,sanitized_metadata)
            VALUES (:audit,:tenant,:actor,'ai.handoff.started',
                    'customer_conversation',:resource,'succeeded',CAST(:metadata AS jsonb))
        """),
        {"audit": uuid4(), "tenant": context.tenant_id,
         "actor": str(context.identity.user_id), "resource": str(conversation_id),
         "metadata": json.dumps({"agent_user_id": str(payload.agent_user_id),
                                  "reason_code": "agent_assigned"})},
    )
    return {"status": "assigned"}


@router.patch("/tenants/{tenant_id}/messaging/conversations/{conversation_id}/status")
async def update_status(
    conversation_id: UUID,
    payload: StatusRequest,
    context: TenantRequestContext = Depends(get_tenant_context),
) -> dict[str, str]:
    conversation = await _conversation(context, conversation_id)
    _require_assigned_or_admin(context, conversation["assigned_agent_id"])
    await context.session.execute(
        text("UPDATE customer_conversations SET status=:status, updated_at=now() WHERE id=:id"),
        {"status": payload.status, "id": conversation_id},
    )
    return {"status": payload.status}


@router.get("/webhooks/whatsapp")
async def verify_whatsapp_webhook(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> Response:
    verification_query = request.scope.get("state", {}).get(
        "whatsapp_verification_query", {}
    )
    mode = verification_query.get("hub.mode")
    verify_token = verification_query.get("hub.verify_token")
    challenge = verification_query.get("hub.challenge")
    expected = settings.whatsapp_webhook_verify_token
    if (
        mode != "subscribe"
        or not challenge
        or expected is None
        or not hmac.compare_digest(verify_token or "", expected.get_secret_value())
    ):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Webhook verification failed")
    return Response(content=challenge, media_type="text/plain")


@router.post("/webhooks/whatsapp")
async def receive_whatsapp_webhook(
    request: Request,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, object]:
    secret = settings.meta_app_secret
    if secret is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Webhook is not configured")
    raw = await request.body()
    signature = request.headers.get("X-Hub-Signature-256")
    signature_status = diagnose_webhook_signature(
        raw, signature, secret.get_secret_value()
    )
    if signature_status is not WebhookSignatureStatus.VALID:
        security_logger.warning(
            "whatsapp_webhook_signature_rejected reason=%s header_present=%s",
            signature_status.value,
            signature is not None,
        )
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid webhook signature")
    try:
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            raise TypeError
    except (json.JSONDecodeError, UnicodeDecodeError, TypeError) as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid webhook payload") from exc
    async with session.begin():
        result = await process_whatsapp_webhook(session, payload)
    security_logger.info(
        "whatsapp_webhook_processed processed=%d duplicates=%d ignored=%d",
        result["processed"],
        result["duplicates"],
        result["ignored"],
    )
    return {"status": "accepted", **result}
