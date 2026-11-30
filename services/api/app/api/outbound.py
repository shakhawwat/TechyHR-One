import json
from datetime import datetime
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import text

from app.api.ai_reviews import DraftAction, _draft, _review
from app.api.dependencies import TenantRequestContext, get_tenant_context
from app.core.config import Settings, get_settings
from app.messaging.outbound import DeliveryEligibilityError, enqueue_approved_draft

router = APIRouter()


class AISettingsView(BaseModel):
    mode: str
    auto_outbound_authorized: bool
    version: int
    updated_by: UUID | None
    updated_at: datetime


class AISettingsUpdate(BaseModel):
    expected_version: int = Field(ge=1)
    mode: Literal["off", "suggest", "auto"]
    authorize_auto_outbound: bool = False


class ApproveEnqueueRequest(DraftAction):
    idempotency_key: str = Field(min_length=8, max_length=128, pattern=r"^[A-Za-z0-9._:-]+$")


class DeliveryView(BaseModel):
    id: UUID
    draft_id: UUID
    conversation_id: UUID
    outgoing_message_id: UUID
    idempotency_key: str
    automatic: bool
    status: str
    attempt_count: int
    maximum_attempts: int
    provider_message_id: str | None
    provider_acceptance: str | None
    last_error_code: str | None
    created_at: datetime
    updated_at: datetime
    sent_at: datetime | None


def _require_admin(context: TenantRequestContext) -> None:
    if context.role != "tenant_admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Tenant administrator required")


async def _audit(
    context: TenantRequestContext, action: str, resource_id: UUID, metadata: dict,
) -> None:
    await context.session.execute(text("""
        INSERT INTO audit_events
          (id,tenant_id,actor_reference,action_type,resource_type,resource_id,
           outcome,sanitized_metadata)
        VALUES (:id,:tenant,:actor,:action,'whatsapp_outbound_delivery',:resource,
                'succeeded',CAST(:metadata AS jsonb))
    """), {"id": uuid4(), "tenant": context.tenant_id,
             "actor": str(context.identity.user_id), "action": action,
             "resource": str(resource_id), "metadata": json.dumps(metadata)})


async def _delivery(context: TenantRequestContext, delivery_id: UUID):
    row = (
        await context.session.execute(text("""
            SELECT delivery.id,delivery.draft_id,delivery.conversation_id,
                   delivery.outgoing_message_id,delivery.idempotency_key,
                   delivery.automatic,delivery.status,delivery.attempt_count,
                   delivery.maximum_attempts,delivery.provider_message_id,
                   delivery.provider_acceptance,delivery.last_error_code,
                   delivery.created_at,delivery.updated_at,delivery.sent_at,
                   conversation.assigned_agent_id
            FROM whatsapp_outbound_deliveries AS delivery
            JOIN customer_conversations AS conversation
              ON conversation.tenant_id=delivery.tenant_id
             AND conversation.id=delivery.conversation_id
            WHERE delivery.id=:id
        """), {"id": delivery_id})
    ).mappings().one_or_none()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Delivery not found")
    if context.role != "tenant_admin" and row["assigned_agent_id"] != context.identity.user_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Conversation assignment required")
    return row


@router.get("/tenants/{tenant_id}/ai/settings", response_model=AISettingsView)
async def get_ai_settings(
    context: TenantRequestContext = Depends(get_tenant_context),
) -> AISettingsView:
    await context.session.execute(text("""
        INSERT INTO tenant_ai_settings (tenant_id,mode,auto_outbound_authorized)
        VALUES (:tenant,'suggest',false) ON CONFLICT DO NOTHING
    """), {"tenant": context.tenant_id})
    row = (
        await context.session.execute(text("""
            SELECT mode,auto_outbound_authorized,version,updated_by,updated_at
            FROM tenant_ai_settings
        """))
    ).mappings().one()
    return AISettingsView(**row)


@router.put("/tenants/{tenant_id}/ai/settings", response_model=AISettingsView)
async def update_ai_settings(
    payload: AISettingsUpdate,
    context: TenantRequestContext = Depends(get_tenant_context),
    settings: Settings = Depends(get_settings),
) -> AISettingsView:
    _require_admin(context)
    await context.session.execute(text("""
        INSERT INTO tenant_ai_settings (tenant_id,mode,auto_outbound_authorized)
        VALUES (:tenant,'suggest',false) ON CONFLICT DO NOTHING
    """), {"tenant": context.tenant_id})
    if payload.mode == "auto" and (
        not payload.authorize_auto_outbound or not settings.whatsapp_messaging_enabled
    ):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "AUTO mode requires explicit authorization and enabled outbound messaging",
        )
    auto_authorized = payload.mode == "auto" and payload.authorize_auto_outbound
    row = (
        await context.session.execute(text("""
            UPDATE tenant_ai_settings
            SET mode=:mode,auto_outbound_authorized=:authorized,
                version=version+1,updated_by=:actor,updated_at=now()
            WHERE version=:expected
            RETURNING mode,auto_outbound_authorized,version,updated_by,updated_at
        """), {"mode": payload.mode, "authorized": auto_authorized,
                 "actor": context.identity.user_id,
                 "expected": payload.expected_version})
    ).mappings().one_or_none()
    if row is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "AI settings are stale")
    await context.session.execute(text("""
        INSERT INTO audit_events
          (id,tenant_id,actor_reference,action_type,resource_type,resource_id,
           outcome,sanitized_metadata)
        VALUES (:id,:tenant,:actor,'ai.settings.updated','tenant_ai_settings',
                :resource,'succeeded',CAST(:metadata AS jsonb))
    """), {"id": uuid4(), "tenant": context.tenant_id,
             "actor": str(context.identity.user_id), "resource": str(context.tenant_id),
             "metadata": json.dumps({"mode": payload.mode,
                                      "auto_outbound_authorized": auto_authorized})})
    return AISettingsView(**row)


@router.post(
    "/tenants/{tenant_id}/ai/drafts/{draft_id}/approve-and-enqueue",
    response_model=DeliveryView, status_code=status.HTTP_202_ACCEPTED,
)
async def approve_and_enqueue(
    draft_id: UUID, payload: ApproveEnqueueRequest,
    context: TenantRequestContext = Depends(get_tenant_context),
) -> DeliveryView:
    current = await _draft(context, draft_id)
    existing_id = await context.session.scalar(
        text("SELECT id FROM whatsapp_outbound_deliveries WHERE draft_id=:draft"),
        {"draft": draft_id},
    )
    if existing_id is not None:
        return DeliveryView(**await _delivery(context, existing_id))
    await context.session.execute(text("""
        INSERT INTO tenant_ai_settings (tenant_id,mode,auto_outbound_authorized)
        VALUES (:tenant,'suggest',false) ON CONFLICT DO NOTHING
    """), {"tenant": context.tenant_id})
    mode = await context.session.scalar(text("SELECT mode FROM tenant_ai_settings"))
    if mode == "off":
        raise HTTPException(status.HTTP_409_CONFLICT, "AI messaging mode is OFF")
    if current["approval_status"] == "pending":
        await _review(
            context, draft_id, payload, target="approved",
            action="ai.draft.approved",
        )
    elif current["approval_status"] != "approved":
        raise HTTPException(status.HTTP_409_CONFLICT, "Draft cannot be enqueued")
    try:
        delivery_id = await enqueue_approved_draft(
            context.session, tenant_id=context.tenant_id, draft_id=draft_id,
            idempotency_key=payload.idempotency_key,
            authorized_by=context.identity.user_id, automatic=False,
        )
    except DeliveryEligibilityError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    await _audit(context, "whatsapp.delivery.enqueued", delivery_id,
                 {"draft_id": str(draft_id), "automatic": False})
    return DeliveryView(**await _delivery(context, delivery_id))


@router.get("/tenants/{tenant_id}/messaging/deliveries", response_model=list[DeliveryView])
async def list_deliveries(
    delivery_status: str | None = Query(default=None, max_length=24),
    context: TenantRequestContext = Depends(get_tenant_context),
) -> list[DeliveryView]:
    rows = (
        await context.session.execute(text("""
            SELECT delivery.id,delivery.draft_id,delivery.conversation_id,
                   delivery.outgoing_message_id,delivery.idempotency_key,
                   delivery.automatic,delivery.status,delivery.attempt_count,
                   delivery.maximum_attempts,delivery.provider_message_id,
                   delivery.provider_acceptance,delivery.last_error_code,
                   delivery.created_at,delivery.updated_at,delivery.sent_at
            FROM whatsapp_outbound_deliveries AS delivery
            JOIN customer_conversations AS conversation
              ON conversation.tenant_id=delivery.tenant_id
             AND conversation.id=delivery.conversation_id
            WHERE (:status IS NULL OR delivery.status=:status)
              AND (:admin OR conversation.assigned_agent_id=:actor)
            ORDER BY delivery.created_at DESC LIMIT 200
        """), {"status": delivery_status, "admin": context.role == "tenant_admin",
                 "actor": context.identity.user_id})
    ).mappings()
    return [DeliveryView(**row) for row in rows]


@router.get("/tenants/{tenant_id}/messaging/deliveries/{delivery_id}", response_model=DeliveryView)
async def get_delivery(
    delivery_id: UUID, context: TenantRequestContext = Depends(get_tenant_context),
) -> DeliveryView:
    return DeliveryView(**await _delivery(context, delivery_id))


@router.get("/tenants/{tenant_id}/ai/operations")
async def ai_operations(
    context: TenantRequestContext = Depends(get_tenant_context),
) -> dict[str, object]:
    _require_admin(context)
    row = (
        await context.session.execute(text("""
            SELECT
              (SELECT count(*) FROM conversation_messages WHERE direction='incoming') incoming_messages,
              (SELECT count(*) FROM ai_processing_jobs WHERE status='pending') pending_ai_jobs,
              (SELECT count(*) FROM ai_processing_jobs WHERE status='completed') completed_ai_jobs,
              (SELECT count(*) FROM ai_processing_jobs WHERE status='failed') failed_ai_jobs,
              (SELECT count(*) FROM ai_reply_drafts) ai_generated_drafts,
              (SELECT count(*) FROM ai_reply_drafts WHERE approval_status='approved') approved_drafts,
              (SELECT count(*) FROM customer_conversations WHERE ai_paused) human_handoffs,
              (SELECT coalesce(sum(model_calls),0) FROM ai_agent_decisions) model_calls,
              (SELECT coalesce(sum(total_tokens),0) FROM ai_agent_decisions) total_tokens,
              (SELECT coalesce(sum(estimated_cost_usd),0) FROM ai_agent_decisions) estimated_cost_usd,
              (SELECT count(*) FROM whatsapp_outbound_deliveries WHERE status='queued') queued_deliveries,
              (SELECT count(*) FROM whatsapp_outbound_deliveries WHERE status='ambiguous') ambiguous_deliveries
        """))
    ).mappings().one()
    return dict(row)
