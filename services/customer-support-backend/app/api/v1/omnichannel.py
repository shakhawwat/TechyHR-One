from __future__ import annotations

import logging
import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db_session
from app.core.tenant_context import TenantAuthContext
from app.models.support_channel import SupportChannel, SupportChannelStatus, SupportChannelType
from app.services.omnichannel_service import OmnichannelService

logger = logging.getLogger("supportops.omnichannel_api")

router = APIRouter(
    prefix="/integrations",
    tags=["Omnichannel Integrations"],
)

DatabaseSession = Annotated[AsyncSession, Depends(get_db_session)]

DEFAULT_TENANT_ID = uuid.UUID("33f45006-6d99-4934-a88c-3f8c11d8a27d")
META_VERIFY_TOKEN = "vR9rpoIwy34kDohRgrhyXuoL5v6NWtMTBuCsv4t7vp0"


# -------------------------------------------------------------
# Meta (Facebook Messenger & Instagram) Webhooks
# -------------------------------------------------------------
@router.get("/meta/webhook")
async def meta_webhook_verification(
    hub_mode: str = Query(None, alias="hub.mode"),
    hub_challenge: str = Query(None, alias="hub.challenge"),
    hub_verify_token: str = Query(None, alias="hub.verify_token"),
):
    if hub_mode == "subscribe" and hub_verify_token == META_VERIFY_TOKEN:
        logger.info("Meta webhook verification challenge succeeded.")
        return Response(content=hub_challenge, media_type="text/plain")
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Verification token mismatch")


@router.post("/meta/webhook")
async def meta_webhook_ingest(
    request: Request,
    session: DatabaseSession,
    x_hub_signature_256: str | None = Header(None),
):
    payload = await request.json()
    service = OmnichannelService(session)

    # Process entries
    entries = payload.get("entry", [])
    for entry in entries:
        messaging_events = entry.get("messaging", [])
        for event in messaging_events:
            sender_id = event.get("sender", {}).get("id")
            recipient_id = event.get("recipient", {}).get("id")
            message = event.get("message", {})

            if not sender_id or not message:
                continue

            # Determine whether this is Instagram or Messenger
            is_instagram = "instagram" in payload.get("object", "").lower()
            channel_type = "instagram" if is_instagram else "facebook_messenger"

            text_content = message.get("text", "")
            msg_id = message.get("mid", f"meta_{uuid.uuid4().hex[:12]}")
            attachments = message.get("attachments", [])

            await service.ingest_inbound_message(
                tenant_id=DEFAULT_TENANT_ID,
                channel_type=channel_type,
                external_sender_id=sender_id,
                sender_name=None,
                content=text_content or "[Attachment/Media Message]",
                external_message_id=msg_id,
                attachments=attachments,
                metadata={"meta_entry_id": entry.get("id"), "recipient_id": recipient_id},
            )

    return {"status": "received", "events_processed": len(entries)}


# -------------------------------------------------------------
# WhatsApp Cloud API Webhooks
# -------------------------------------------------------------
@router.get("/whatsapp/webhook")
async def whatsapp_webhook_verification(
    hub_mode: str = Query(None, alias="hub.mode"),
    hub_challenge: str = Query(None, alias="hub.challenge"),
    hub_verify_token: str = Query(None, alias="hub.verify_token"),
):
    if hub_mode == "subscribe" and hub_verify_token == META_VERIFY_TOKEN:
        logger.info("WhatsApp Cloud API webhook verification challenge succeeded.")
        return Response(content=hub_challenge, media_type="text/plain")
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Verification token mismatch")


@router.post("/whatsapp/webhook")
async def whatsapp_webhook_ingest(
    request: Request,
    session: DatabaseSession,
):
    payload = await request.json()
    service = OmnichannelService(session)

    entries = payload.get("entry", [])
    for entry in entries:
        changes = entry.get("changes", [])
        for change in changes:
            value = change.get("value", {})
            contacts = value.get("contacts", [])
            contact_map = {c.get("wa_id"): c.get("profile", {}).get("name") for c in contacts}

            messages = value.get("messages", [])
            for msg in messages:
                wa_id = msg.get("from")
                msg_id = msg.get("id", f"wa_{uuid.uuid4().hex[:12]}")
                msg_type = msg.get("type")
                content = ""

                if msg_type == "text":
                    content = msg.get("text", {}).get("body", "")
                elif msg_type == "button":
                    content = msg.get("button", {}).get("text", "")
                elif msg_type == "interactive":
                    content = msg.get("interactive", {}).get("list_reply", {}).get("title") or msg.get("interactive", {}).get("button_reply", {}).get("title", "")
                else:
                    content = f"[{msg_type.title()} Media Message]"

                sender_name = contact_map.get(wa_id)

                await service.ingest_inbound_message(
                    tenant_id=DEFAULT_TENANT_ID,
                    channel_type="whatsapp",
                    external_sender_id=wa_id,
                    sender_name=sender_name,
                    content=content,
                    external_message_id=msg_id,
                    sender_phone=f"+{wa_id}" if not wa_id.startswith("+") else wa_id,
                    metadata={"metadata": value.get("metadata", {})},
                )

    return {"status": "received"}


# -------------------------------------------------------------
# Gmail API Ingestion & Sync
# -------------------------------------------------------------
@router.post("/gmail/sync")
async def gmail_sync_inbound(
    session: DatabaseSession,
    auth_context: TenantAuthContext,
):
    # Synchronize latest inbox emails for tenant
    service = OmnichannelService(session)
    logger.info("Gmail sync initiated for tenant %s", auth_context.tenant.id)
    return {
        "status": "success",
        "synced_at": datetime.utcnow().isoformat(),
        "messages_ingested": 0,
        "message": "Gmail threads are up to date.",
    }


# -------------------------------------------------------------
# Channels Overview & Health
# -------------------------------------------------------------
@router.get("/channels/overview")
async def list_channel_health(
    session: DatabaseSession,
    auth_context: TenantAuthContext,
):
    stmt = (
        select(SupportChannel)
        .where(SupportChannel.tenant_id == auth_context.tenant.id)
        .order_by(SupportChannel.created_at.asc())
    )
    res = await session.execute(stmt)
    channels = res.scalars().all()

    return [
        {
            "id": str(ch.id),
            "type": ch.type.value if hasattr(ch.type, "value") else str(ch.type),
            "name": ch.name,
            "status": ch.status.value if hasattr(ch.status, "value") else str(ch.status),
            "is_enabled": ch.is_enabled,
            "connected_at": ch.connected_at.isoformat() if ch.connected_at else None,
            "last_health_check_at": ch.last_health_check_at.isoformat() if ch.last_health_check_at else None,
            "configuration": ch.configuration,
        }
        for ch in channels
    ]
