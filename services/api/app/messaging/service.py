import hashlib
import json
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


class ConversationNotFoundError(RuntimeError):
    pass


class CustomerServiceWindowClosedError(RuntimeError):
    pass


class AgentPermissionError(RuntimeError):
    pass


STATUS_RANK = {"queued": 0, "sent": 1, "delivered": 2, "read": 3}


def _provider_time(value: str | None) -> datetime:
    try:
        return datetime.fromtimestamp(int(value or "0"), UTC)
    except (ValueError, OSError, OverflowError):
        return datetime.now(UTC)


async def resolve_webhook_tenant(session: AsyncSession, phone_number_id: str) -> UUID | None:
    return await session.scalar(
        text("SELECT resolve_whatsapp_tenant(:phone_number_id)"),
        {"phone_number_id": phone_number_id},
    )


async def process_whatsapp_webhook(session: AsyncSession, payload: dict[str, Any]) -> dict[str, int]:
    processed = duplicates = ignored = 0
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            phone_id = str(value.get("metadata", {}).get("phone_number_id", ""))
            tenant_id = await resolve_webhook_tenant(session, phone_id) if phone_id else None
            if tenant_id is None:
                ignored += 1
                continue
            await session.execute(
                text("SELECT set_config('app.tenant_id', :tenant, true)"),
                {"tenant": str(tenant_id)},
            )
            account_id = await session.scalar(
                text("SELECT id FROM messaging_channel_accounts WHERE channel='whatsapp' AND external_account_id=:phone"),
                {"phone": phone_id},
            )
            ai_mode = await session.scalar(
                text("SELECT mode FROM tenant_ai_settings WHERE tenant_id=:tenant"),
                {"tenant": tenant_id},
            )
            if ai_mode is None:
                await session.execute(text("""
                    INSERT INTO tenant_ai_settings (tenant_id,mode,auto_outbound_authorized)
                    VALUES (:tenant,'suggest',false) ON CONFLICT DO NOTHING
                """), {"tenant": tenant_id})
                ai_mode = "suggest"
            for message in value.get("messages", []):
                provider_id = str(message.get("id", ""))
                sender = str(message.get("from", ""))
                if not provider_id or not sender or account_id is None:
                    ignored += 1
                    continue
                dedup = hashlib.sha256(f"message:{provider_id}".encode()).hexdigest()
                inserted = await session.scalar(
                    text("""
                        INSERT INTO messaging_webhook_events
                          (id, tenant_id, deduplication_key, event_kind)
                        VALUES (:id, :tenant, :key, 'message')
                        ON CONFLICT (tenant_id, deduplication_key) DO NOTHING
                        RETURNING id
                    """),
                    {"id": uuid4(), "tenant": tenant_id, "key": dedup},
                )
                if inserted is None:
                    duplicates += 1
                    continue
                occurred = _provider_time(message.get("timestamp"))
                conversation_id = await session.scalar(
                    text("""
                        INSERT INTO customer_conversations
                          (id, tenant_id, channel_account_id, channel, external_participant_id,
                           status, last_customer_message_at, last_message_at, updated_at)
                        VALUES (:id, :tenant, :account, 'whatsapp', :participant,
                                'open', :occurred, :occurred, now())
                        ON CONFLICT (tenant_id, channel_account_id, external_participant_id)
                        DO UPDATE SET last_customer_message_at=GREATEST(
                                          customer_conversations.last_customer_message_at,
                                          EXCLUDED.last_customer_message_at),
                                      last_message_at=GREATEST(
                                          customer_conversations.last_message_at,
                                          EXCLUDED.last_message_at),
                                      status=CASE WHEN customer_conversations.status='closed'
                                                  THEN 'open' ELSE customer_conversations.status END,
                                      updated_at=now()
                        RETURNING id
                    """),
                    {"id": uuid4(), "tenant": tenant_id, "account": account_id,
                     "participant": sender, "occurred": occurred},
                )
                message_type = "text" if message.get("type") == "text" else "system"
                body = message.get("text", {}).get("body") if message_type == "text" else None
                incoming_message_id = await session.scalar(
                    text("""
                        INSERT INTO conversation_messages
                          (id, tenant_id, conversation_id, direction, message_type, body,
                           provider_message_id, delivery_status, provider_timestamp, occurred_at)
                        VALUES (:id, :tenant, :conversation, 'incoming', :type, :body,
                                :provider_id, 'received', :occurred, :occurred)
                        ON CONFLICT (tenant_id, provider_message_id) WHERE provider_message_id IS NOT NULL
                        DO NOTHING
                        RETURNING id
                    """),
                    {"id": uuid4(), "tenant": tenant_id, "conversation": conversation_id,
                     "type": message_type, "body": str(body)[:4096] if body else None,
                     "provider_id": provider_id, "occurred": occurred},
                )
                if (
                    ai_mode != "off" and incoming_message_id is not None
                    and message_type == "text" and body
                ):
                    await session.execute(
                        text("""
                            INSERT INTO ai_processing_jobs
                              (id, tenant_id, conversation_id, incoming_message_id)
                            VALUES (:id, :tenant, :conversation, :message)
                            ON CONFLICT (tenant_id, incoming_message_id) DO NOTHING
                        """),
                        {
                            "id": uuid4(),
                            "tenant": tenant_id,
                            "conversation": conversation_id,
                            "message": incoming_message_id,
                        },
                    )
                processed += 1

            for status in value.get("statuses", []):
                provider_id = str(status.get("id", ""))
                state = str(status.get("status", ""))
                stamp = str(status.get("timestamp", ""))
                if not provider_id or state not in {*STATUS_RANK, "failed"}:
                    ignored += 1
                    continue
                canonical = json.dumps([provider_id, state, stamp], separators=(",", ":"))
                dedup = hashlib.sha256(f"status:{canonical}".encode()).hexdigest()
                inserted = await session.scalar(
                    text("""
                        INSERT INTO messaging_webhook_events
                          (id, tenant_id, deduplication_key, event_kind)
                        VALUES (:id, :tenant, :key, 'status')
                        ON CONFLICT (tenant_id, deduplication_key) DO NOTHING RETURNING id
                    """),
                    {"id": uuid4(), "tenant": tenant_id, "key": dedup},
                )
                if inserted is None:
                    duplicates += 1
                    continue
                current = await session.scalar(
                    text("SELECT delivery_status FROM conversation_messages WHERE provider_message_id=:id"),
                    {"id": provider_id},
                )
                should_update = (
                    current is not None
                    and (state == "failed" and current in {"queued", "sent"}
                         or state in STATUS_RANK and STATUS_RANK[state] > STATUS_RANK.get(current, -1))
                )
                if should_update:
                    error_code = None
                    if state == "failed" and status.get("errors"):
                        error_code = str(status["errors"][0].get("code", "unknown"))[:64]
                    await session.execute(
                        text("UPDATE conversation_messages SET delivery_status=:state, error_code=:error WHERE provider_message_id=:id"),
                        {"state": state, "error": error_code, "id": provider_id},
                    )
                    await session.execute(
                        text("""
                            UPDATE whatsapp_outbound_deliveries
                            SET status=CASE WHEN :state='failed' THEN 'failed' ELSE status END,
                                last_error_code=CASE WHEN :state='failed' THEN :error ELSE last_error_code END,
                                updated_at=now()
                            WHERE provider_message_id=:id
                        """),
                        {"state": state, "error": error_code, "id": provider_id},
                    )
                    await session.execute(
                        text("""
                            UPDATE customer_conversations
                            SET updated_at=now()
                            WHERE id=(SELECT conversation_id FROM conversation_messages WHERE provider_message_id=:id LIMIT 1)
                        """),
                        {"id": provider_id},
                    )
                processed += 1
    return {"processed": processed, "duplicates": duplicates, "ignored": ignored}


def customer_window_is_open(last_customer_message_at: datetime | None) -> bool:
    return bool(
        last_customer_message_at
        and last_customer_message_at >= datetime.now(UTC) - timedelta(hours=24)
    )
