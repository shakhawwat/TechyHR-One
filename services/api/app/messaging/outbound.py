from __future__ import annotations

from dataclasses import dataclass
import json
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.messaging.service import customer_window_is_open
from app.messaging.whatsapp import WhatsAppAPIError, WhatsAppCloudClient


class DeliveryEligibilityError(RuntimeError):
    pass


@dataclass(frozen=True)
class DeliveryClaim:
    id: UUID
    tenant_id: UUID
    attempt_count: int
    maximum_attempts: int


async def enqueue_approved_draft(
    session: AsyncSession,
    *,
    tenant_id: UUID,
    draft_id: UUID,
    idempotency_key: str,
    authorized_by: UUID | None,
    automatic: bool,
) -> UUID:
    row = (
        await session.execute(text("""
            SELECT draft.id,draft.conversation_id,draft.incoming_message_id,
                   draft.draft_body,draft.intent,draft.approval_status,
                   cardinality(draft.grounded_knowledge_ids) AS grounding_count,
                   conversation.assigned_agent_id,conversation.ai_paused,
                   conversation.last_customer_message_at,
                   decision.decision,decision.escalation_required,
                   settings.mode,settings.auto_outbound_authorized
            FROM ai_reply_drafts AS draft
            JOIN ai_processing_jobs AS job
              ON job.tenant_id=draft.tenant_id AND job.id=draft.job_id
            JOIN ai_agent_decisions AS decision
              ON decision.tenant_id=job.tenant_id AND decision.job_id=job.id
            JOIN customer_conversations AS conversation
              ON conversation.tenant_id=draft.tenant_id
             AND conversation.id=draft.conversation_id
            JOIN tenant_ai_settings AS settings ON settings.tenant_id=draft.tenant_id
            WHERE draft.id=:draft
            FOR UPDATE OF draft,conversation
        """), {"draft": draft_id})
    ).mappings().one_or_none()
    if row is None:
        raise DeliveryEligibilityError("draft_not_found")
    if row["approval_status"] != "approved":
        raise DeliveryEligibilityError("draft_not_approved")
    if not customer_window_is_open(row["last_customer_message_at"]):
        raise DeliveryEligibilityError("customer_service_window_closed")
    if row["escalation_required"] or row["decision"] == "human_handoff":
        raise DeliveryEligibilityError("draft_requires_human_handoff")
    if automatic:
        if row["mode"] != "auto" or not row["auto_outbound_authorized"]:
            raise DeliveryEligibilityError("auto_mode_not_authorized")
        if (
            row["decision"] not in {"approved", "clarification_needed"}
            or (row["grounding_count"] < 1 and row["intent"] != "greeting" and row["decision"] != "clarification_needed")
        ):
            raise DeliveryEligibilityError("draft_not_grounded_and_approved")
        if row["assigned_agent_id"] is not None or row["ai_paused"]:
            raise DeliveryEligibilityError("conversation_human_owned")

    existing = await session.scalar(text("""
        SELECT id FROM whatsapp_outbound_deliveries
        WHERE draft_id=:draft OR idempotency_key=:key
    """), {"draft": draft_id, "key": idempotency_key})
    if existing is not None:
        return existing

    outgoing_id = uuid4()
    await session.execute(text("""
        INSERT INTO conversation_messages
          (id,tenant_id,conversation_id,direction,message_type,body,
           client_message_id,delivery_status,occurred_at)
        VALUES (:id,:tenant,:conversation,'outgoing','text',:body,
                :client,'queued',now())
    """), {"id": outgoing_id, "tenant": tenant_id,
             "conversation": row["conversation_id"], "body": row["draft_body"],
             "client": f"ai:{idempotency_key}"[:255]})
    await session.execute(text("""
        UPDATE customer_conversations
        SET last_message_at=now(), updated_at=now()
        WHERE id=:conversation
    """), {"conversation": row["conversation_id"]})
    delivery_id = uuid4()
    await session.execute(text("""
        INSERT INTO whatsapp_outbound_deliveries
          (id,tenant_id,draft_id,conversation_id,incoming_message_id,
           outgoing_message_id,idempotency_key,automatic,authorized_by)
        VALUES (:id,:tenant,:draft,:conversation,:incoming,:outgoing,:key,:automatic,:actor)
    """), {"id": delivery_id, "tenant": tenant_id, "draft": draft_id,
             "conversation": row["conversation_id"],
             "incoming": row["incoming_message_id"], "outgoing": outgoing_id,
             "key": idempotency_key, "automatic": automatic,
             "actor": authorized_by})
    return delivery_id


async def claim_next_delivery(
    session: AsyncSession, *, tenant_id: UUID, worker_id: str, lease_seconds: int = 60,
) -> DeliveryClaim | None:
    if not 5 <= lease_seconds <= 900:
        raise ValueError("lease_seconds must be between 5 and 900")
    row = (
        await session.execute(text("""
            WITH candidate AS (
              SELECT id FROM whatsapp_outbound_deliveries
              WHERE tenant_id=:tenant AND attempt_count < maximum_attempts
                AND ((status IN ('queued','retry') AND available_at<=now())
                     OR (status='processing' AND lease_expires_at<now()))
              ORDER BY created_at,id FOR UPDATE SKIP LOCKED LIMIT 1
            )
            UPDATE whatsapp_outbound_deliveries AS delivery
            SET status='processing',attempt_count=attempt_count+1,claimed_by=:worker,
                lease_expires_at=now()+make_interval(secs=>:lease),updated_at=now()
            FROM candidate WHERE delivery.id=candidate.id
            RETURNING delivery.id,delivery.tenant_id,delivery.attempt_count,
                      delivery.maximum_attempts
        """), {"tenant": tenant_id, "worker": worker_id[:128], "lease": lease_seconds})
    ).mappings().one_or_none()
    return DeliveryClaim(**row) if row else None


class WhatsAppDeliveryWorker:
    def __init__(
        self, session_factory: async_sessionmaker[AsyncSession], *, tenant_id: UUID,
        worker_id: str, settings: Settings, client: WhatsAppCloudClient | None = None,
        lease_seconds: int = 60,
    ) -> None:
        self.session_factory = session_factory
        self.tenant_id = tenant_id
        self.worker_id = worker_id[:128]
        self.settings = settings
        self.client = client or WhatsAppCloudClient(settings)
        self.lease_seconds = lease_seconds

    async def process_once(self) -> bool:
        if not self.settings.whatsapp_messaging_enabled:
            return False
        async with self.session_factory() as session:
            async with session.begin():
                await session.execute(
                    text("SELECT set_config('app.tenant_id',:tenant,true)"),
                    {"tenant": str(self.tenant_id)},
                )
                claim = await claim_next_delivery(
                    session, tenant_id=self.tenant_id, worker_id=self.worker_id,
                    lease_seconds=self.lease_seconds,
                )
        if claim is None:
            return False
        try:
            values = await self._load(claim)
            result = await self.client.send(
                recipient=values["external_participant_id"], message_type="text",
                body=values["body"], template_name=None, template_language=None,
            )
            await self._sent(claim, result.provider_message_id)
        except WhatsAppAPIError as exc:
            await self._failed(claim, exc)
        except DeliveryEligibilityError as exc:
            await self._cancel(claim, str(exc))
        return True

    async def _load(self, claim: DeliveryClaim):
        async with self.session_factory() as session:
            async with session.begin():
                await session.execute(text("SELECT set_config('app.tenant_id',:tenant,true)"), {"tenant": str(claim.tenant_id)})
                row = (
                    await session.execute(text("""
                        SELECT delivery.automatic,message.body,
                               conversation.external_participant_id,
                               conversation.last_customer_message_at,
                               conversation.assigned_agent_id,conversation.ai_paused,
                               membership.status AS authorizer_status,
                               membership.role AS authorizer_role,
                               delivery.authorized_by,
                               settings.mode,settings.auto_outbound_authorized
                        FROM whatsapp_outbound_deliveries AS delivery
                        JOIN conversation_messages AS message
                          ON message.tenant_id=delivery.tenant_id
                         AND message.id=delivery.outgoing_message_id
                        JOIN customer_conversations AS conversation
                          ON conversation.tenant_id=delivery.tenant_id
                         AND conversation.id=delivery.conversation_id
                        LEFT JOIN tenant_memberships AS membership
                          ON membership.tenant_id=delivery.tenant_id
                         AND membership.user_id=delivery.authorized_by
                        JOIN tenant_ai_settings AS settings
                          ON settings.tenant_id=delivery.tenant_id
                        WHERE delivery.id=:id AND delivery.status='processing'
                          AND delivery.claimed_by=:worker
                    """), {"id": claim.id, "worker": self.worker_id})
                ).mappings().one()
                if not customer_window_is_open(row["last_customer_message_at"]):
                    raise DeliveryEligibilityError("customer_service_window_closed")
                if row["mode"] == "off":
                    raise DeliveryEligibilityError("ai_mode_off")
                if row["automatic"] and (row["assigned_agent_id"] is not None or row["ai_paused"]):
                    raise DeliveryEligibilityError("conversation_human_owned")
                if row["automatic"] and (
                    row["mode"] != "auto" or not row["auto_outbound_authorized"]
                ):
                    raise DeliveryEligibilityError("auto_mode_not_authorized")
                if not row["automatic"] and row["authorizer_status"] != "active":
                    raise DeliveryEligibilityError("authorizer_inactive")
                if (
                    not row["automatic"] and row["assigned_agent_id"] is not None
                    and row["assigned_agent_id"] != row["authorized_by"]
                    and row["authorizer_role"] != "tenant_admin"
                ):
                    raise DeliveryEligibilityError("conversation_assignment_changed")
                return row

    async def _sent(self, claim: DeliveryClaim, provider_id: str) -> None:
        async with self.session_factory() as session:
            async with session.begin():
                await session.execute(text("SELECT set_config('app.tenant_id',:tenant,true)"), {"tenant": str(claim.tenant_id)})
                await session.execute(text("""
                    WITH completed AS (
                      UPDATE whatsapp_outbound_deliveries
                      SET status='sent',provider_message_id=:provider,
                          provider_acceptance='accepted',sent_at=now(),updated_at=now(),
                          claimed_by=NULL,lease_expires_at=NULL,last_error_code=NULL
                      WHERE id=:id AND status='processing' AND claimed_by=:worker
                      RETURNING outgoing_message_id, conversation_id
                    ),
                    updated_msg AS (
                      UPDATE conversation_messages AS message
                      SET provider_message_id=:provider,delivery_status='sent'
                      FROM completed WHERE message.id=completed.outgoing_message_id
                    )
                    UPDATE customer_conversations
                    SET last_message_at=now(), updated_at=now()
                    FROM completed WHERE customer_conversations.id=completed.conversation_id
                """), {"id": claim.id, "worker": self.worker_id, "provider": provider_id})
                await self._audit(session, claim, "whatsapp.delivery.sent", {"status": "sent"})

    async def _failed(self, claim: DeliveryClaim, exc: WhatsAppAPIError) -> None:
        ambiguous = exc.message_acceptance == "unknown"
        retryable = exc.category == "rate_limited" and not ambiguous
        exhausted = claim.attempt_count >= claim.maximum_attempts
        state = "ambiguous" if ambiguous else "retry" if retryable and not exhausted else "failed"
        delay = min(2 ** claim.attempt_count, 300)
        async with self.session_factory() as session:
            async with session.begin():
                await session.execute(text("SELECT set_config('app.tenant_id',:tenant,true)"), {"tenant": str(claim.tenant_id)})
                await session.execute(text("""
                    WITH failed AS (
                      UPDATE whatsapp_outbound_deliveries
                      SET status=:state,provider_acceptance=:acceptance,
                          last_error_code=:error,available_at=CASE WHEN :retry
                            THEN now()+make_interval(secs=>:delay) ELSE available_at END,
                          claimed_by=NULL,lease_expires_at=NULL,updated_at=now()
                      WHERE id=:id AND status='processing' AND claimed_by=:worker
                      RETURNING outgoing_message_id, conversation_id
                    ),
                    updated_conv AS (
                      UPDATE customer_conversations
                      SET updated_at=now()
                      FROM failed WHERE customer_conversations.id=failed.conversation_id
                    )
                    UPDATE conversation_messages AS message
                    SET delivery_status=CASE WHEN :state='failed' THEN 'failed' ELSE 'queued' END,
                        error_code=:error
                    FROM failed WHERE message.id=failed.outgoing_message_id
                """), {"state": state, "acceptance": exc.message_acceptance,
                         "error": exc.category[:64], "retry": state == "retry",
                         "delay": delay, "id": claim.id, "worker": self.worker_id})
                await self._audit(
                    session, claim, "whatsapp.delivery.failed",
                    {"status": state, "error_code": exc.category[:64]},
                )

    async def _cancel(self, claim: DeliveryClaim, code: str) -> None:
        async with self.session_factory() as session:
            async with session.begin():
                await session.execute(text("SELECT set_config('app.tenant_id',:tenant,true)"), {"tenant": str(claim.tenant_id)})
                await session.execute(text("""
                    WITH cancelled AS (
                      UPDATE whatsapp_outbound_deliveries
                      SET status='cancelled',last_error_code=:error,claimed_by=NULL,
                          lease_expires_at=NULL,updated_at=now()
                      WHERE id=:id AND status='processing' AND claimed_by=:worker
                      RETURNING outgoing_message_id
                    )
                    UPDATE conversation_messages AS message SET delivery_status='failed',
                        error_code=:error FROM cancelled
                    WHERE message.id=cancelled.outgoing_message_id
                """), {"id": claim.id, "worker": self.worker_id, "error": code[:64]})
                await self._audit(
                    session, claim, "whatsapp.delivery.cancelled",
                    {"status": "cancelled", "error_code": code[:64]},
                )

    async def _audit(
        self, session: AsyncSession, claim: DeliveryClaim, action: str, metadata: dict,
    ) -> None:
        await session.execute(text("""
            INSERT INTO audit_events
              (id,tenant_id,actor_reference,action_type,resource_type,resource_id,
               outcome,sanitized_metadata)
            VALUES (:id,:tenant,:actor,:action,'whatsapp_outbound_delivery',
                    :resource,'succeeded',CAST(:metadata AS jsonb))
        """), {"id": uuid4(), "tenant": claim.tenant_id,
                 "actor": f"delivery_worker:{self.worker_id}", "action": action,
                 "resource": str(claim.id), "metadata": json.dumps(metadata)})
