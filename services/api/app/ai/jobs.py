from __future__ import annotations

from dataclasses import dataclass
import logging
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.ai.mock import DeterministicMockAgentBackend
from app.ai.groq import GroqProviderError
from app.ai.orchestration import ConversationAgentBackend
from app.ai.graph import AIConversationGraph, checkpoint_key
from app.ai.schemas import ConversationTurn, DecisionStatus, OrchestrationRequest
from app.core.config import Settings, get_settings
from app.messaging.outbound import DeliveryEligibilityError, enqueue_approved_draft

logger = logging.getLogger("techyhr.ai.worker")


@dataclass(frozen=True)
class JobClaim:
    id: UUID
    tenant_id: UUID
    conversation_id: UUID
    incoming_message_id: UUID
    attempt_count: int
    maximum_attempts: int


class JobLeaseLostError(RuntimeError):
    pass


async def set_worker_tenant(session: AsyncSession, tenant_id: UUID) -> None:
    if not session.in_transaction():
        raise RuntimeError("Worker tenant context requires an active transaction")
    await session.execute(
        text("SELECT set_config('app.tenant_id', :tenant, true)"),
        {"tenant": str(tenant_id)},
    )


async def claim_next_job(
    session: AsyncSession,
    *,
    tenant_id: UUID,
    worker_id: str,
    lease_seconds: int = 60,
) -> JobClaim | None:
    if not 5 <= lease_seconds <= 900:
        raise ValueError("lease_seconds must be between 5 and 900")
    row = (
        await session.execute(
            text("""
                WITH candidate AS (
                  SELECT job.id
                  FROM ai_processing_jobs AS job
                  JOIN customer_conversations AS conversation
                    ON conversation.tenant_id=job.tenant_id
                   AND conversation.id=job.conversation_id
                  WHERE job.tenant_id=:tenant
                    AND conversation.assigned_agent_id IS NULL
                    AND NOT conversation.ai_paused
                    AND job.attempt_count < job.maximum_attempts
                    AND (
                      (job.status='pending' AND job.available_at <= now())
                      OR (job.status='processing' AND job.lease_expires_at < now())
                    )
                    AND NOT EXISTS (
                      SELECT 1 FROM ai_processing_jobs AS active
                      WHERE active.tenant_id=job.tenant_id
                        AND active.conversation_id=job.conversation_id
                        AND active.id<>job.id
                        AND active.status='processing'
                        AND active.lease_expires_at >= now()
                    )
                  ORDER BY job.created_at, job.id
                  FOR UPDATE SKIP LOCKED
                  LIMIT 1
                ), locked AS (
                  SELECT candidate.id
                  FROM candidate
                  JOIN ai_processing_jobs AS selected ON selected.id=candidate.id
                  WHERE pg_try_advisory_xact_lock(
                    hashtextextended(
                      selected.tenant_id::text || ':' || selected.conversation_id::text, 0
                    )
                  )
                )
                UPDATE ai_processing_jobs AS job
                SET status='processing',
                    attempt_count=job.attempt_count+1,
                    claimed_by=:worker,
                    lease_expires_at=now() + make_interval(secs => :lease_seconds),
                    updated_at=now()
                FROM locked
                WHERE job.id=locked.id
                RETURNING job.id, job.tenant_id, job.conversation_id,
                          job.incoming_message_id, job.attempt_count, job.maximum_attempts
            """),
            {
                "tenant": tenant_id,
                "worker": worker_id[:128],
                "lease_seconds": lease_seconds,
            },
        )
    ).mappings().one_or_none()
    return JobClaim(**row) if row else None


class AIJobWorker:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        *,
        tenant_id: UUID,
        worker_id: str,
        backend: ConversationAgentBackend | None = None,
        lease_seconds: int = 60,
        settings: Settings | None = None,
    ) -> None:
        self.session_factory = session_factory
        self.tenant_id = tenant_id
        self.worker_id = worker_id[:128]
        self.orchestrator = AIConversationGraph(backend or DeterministicMockAgentBackend())
        self.lease_seconds = lease_seconds
        self.settings = settings or get_settings()

    async def process_once(self) -> bool:
        async with self.session_factory() as session:
            async with session.begin():
                await set_worker_tenant(session, self.tenant_id)
                claim = await claim_next_job(
                    session,
                    tenant_id=self.tenant_id,
                    worker_id=self.worker_id,
                    lease_seconds=self.lease_seconds,
                )
        if claim is None:
            return False
        try:
            request = await self._load_request(claim)
            result = await self.orchestrator.run(request)
            await self._complete(claim, result)
        except GroqProviderError as exc:
            await self._retry_or_fail(claim, error_code=exc.code, retryable=exc.retryable)
        except Exception:
            logger.exception("ai_job_processing_failed job_id=%s", claim.id)
            await self._retry_or_fail(claim, error_code="orchestration_error", retryable=True)
        return True

    async def _load_request(self, claim: JobClaim) -> OrchestrationRequest:
        async with self.session_factory() as session:
            async with session.begin():
                await set_worker_tenant(session, claim.tenant_id)
                row = (
                    await session.execute(
                        text("""
                            SELECT message.body, message.provider_message_id,
                                   conversation.assigned_agent_id, conversation.ai_paused
                            FROM ai_processing_jobs AS job
                            JOIN conversation_messages AS message
                              ON message.tenant_id=job.tenant_id
                             AND message.id=job.incoming_message_id
                            JOIN customer_conversations AS conversation
                              ON conversation.tenant_id=job.tenant_id
                             AND conversation.id=job.conversation_id
                            WHERE job.id=:job AND job.status='processing'
                              AND job.claimed_by=:worker
                        """),
                        {"job": claim.id, "worker": self.worker_id},
                    )
                ).mappings().one()
                history_rows = (
                    await session.execute(
                        text("""
                            SELECT direction, body
                            FROM conversation_messages
                            WHERE conversation_id=:conversation AND body IS NOT NULL
                              AND id<>:incoming
                            ORDER BY occurred_at DESC, created_at DESC
                            LIMIT 8
                        """),
                        {
                            "conversation": claim.conversation_id,
                            "incoming": claim.incoming_message_id,
                        },
                    )
                ).mappings().all()
                knowledge_rows = (
                    await session.execute(
                        text("""
                            SELECT id, title, category, content
                            FROM ai_knowledge_items
                            WHERE approved AND approval_status='approved' AND active
                            ORDER BY updated_at DESC, id
                            LIMIT 6
                        """)
                    )
                ).mappings().all()
                rule_rows = (
                    await session.execute(text("""
                        SELECT id,name,priority,match_type,match_conditions,action,target_department
                        FROM ai_handover_rules WHERE enabled ORDER BY priority,id LIMIT 100
                    """))
                ).mappings().all()
                graph_state = (
                    await session.execute(text("""
                        SELECT unresolved_count,failure_count
                        FROM ai_conversation_graph_state WHERE conversation_id=:conversation
                    """), {"conversation": claim.conversation_id})
                ).mappings().one_or_none()
        history = tuple(
            ConversationTurn(
                role="customer" if item["direction"] == "incoming" else "assistant",
                text=item["body"],
            )
            for item in reversed(history_rows)
        )
        from app.ai.schemas import HandoverRule, KnowledgeItem
        return OrchestrationRequest(
            tenant_id=claim.tenant_id,
            conversation_id=claim.conversation_id,
            incoming_message_id=claim.incoming_message_id,
            provider_message_id=row["provider_message_id"],
            text=row["body"],
            recent_context=history,
            knowledge=tuple(KnowledgeItem(**item) for item in knowledge_rows),
            handover_rules=tuple(HandoverRule(**item) for item in rule_rows),
            unresolved_count=graph_state["unresolved_count"] if graph_state else 0,
            failure_count=graph_state["failure_count"] if graph_state else 0,
            human_assigned=row["assigned_agent_id"] is not None or row["ai_paused"],
        )

    async def _complete(self, claim: JobClaim, result) -> None:
        async with self.session_factory() as session:
            async with session.begin():
                await set_worker_tenant(session, claim.tenant_id)
                owns_lease = await session.scalar(
                    text("""
                        SELECT 1 FROM ai_processing_jobs AS job
                        JOIN customer_conversations AS conversation
                          ON conversation.tenant_id=job.tenant_id
                         AND conversation.id=job.conversation_id
                        WHERE job.id=:job AND job.status='processing'
                          AND job.claimed_by=:worker AND job.lease_expires_at >= now()
                          AND conversation.assigned_agent_id IS NULL
                          AND NOT conversation.ai_paused
                        FOR UPDATE
                    """),
                    {"job": claim.id, "worker": self.worker_id},
                )
                if owns_lease is None:
                    raise JobLeaseLostError("AI job lease is no longer owned")
                if result.draft is not None:
                    await session.execute(text("""
                        INSERT INTO tenant_ai_settings (tenant_id,mode,auto_outbound_authorized)
                        VALUES (:tenant,'suggest',false) ON CONFLICT DO NOTHING
                    """), {"tenant": claim.tenant_id})
                    ai_settings = (
                        await session.execute(text("""
                            SELECT mode,auto_outbound_authorized
                            FROM tenant_ai_settings
                        """))
                    ).mappings().one()
                    auto_eligible = (
                        self.settings.whatsapp_messaging_enabled
                        and ai_settings["mode"] == "auto"
                        and ai_settings["auto_outbound_authorized"]
                        and (
                            (result.decision.status is DecisionStatus.APPROVED and (bool(result.draft.grounded_knowledge_ids) or result.intake.intent.value == "greeting"))
                            or (result.decision.status is DecisionStatus.CLARIFICATION_NEEDED and bool(result.draft.text))
                        )
                        and not result.intake.sensitive
                        and not result.intake.urgent
                        and not result.intake.human_requested
                    )
                    await session.execute(
                        text("""
                            INSERT INTO ai_reply_drafts
                              (id, tenant_id, conversation_id, incoming_message_id, job_id,
                               draft_body, detected_language, intent, approval_status,
                               grounded_knowledge_ids)
                            VALUES (:id,:tenant,:conversation,:incoming,:job,:body,:language,
                                    :intent,:approval,:grounding)
                            ON CONFLICT (tenant_id, incoming_message_id) DO UPDATE
                            SET draft_body=EXCLUDED.draft_body,
                                detected_language=EXCLUDED.detected_language,
                                intent=EXCLUDED.intent,approval_status='pending',
                                reviewed_by=NULL,reviewed_at=NULL,review_reason_code=NULL,
                                grounded_knowledge_ids=EXCLUDED.grounded_knowledge_ids,
                                version=ai_reply_drafts.version+1,updated_at=now()
                            WHERE ai_reply_drafts.approval_status='regeneration_requested'
                        """),
                        {
                            "id": uuid4(), "tenant": claim.tenant_id,
                            "conversation": claim.conversation_id,
                            "incoming": claim.incoming_message_id, "job": claim.id,
                            "body": result.draft.text,
                            "language": result.intake.language.value,
                            "intent": result.intake.intent.value,
                            "approval": "approved" if auto_eligible else "pending",
                            "grounding": list(result.draft.grounded_knowledge_ids),
                        },
                    )
                usages = result.usage
                provider = usages[0].provider if usages else None
                model = usages[0].model if usages else None
                prompt_tokens = sum(item.prompt_tokens for item in usages) if usages else None
                completion_tokens = sum(item.completion_tokens for item in usages) if usages else None
                total_tokens = sum(item.total_tokens for item in usages) if usages else None
                latency_ms = sum(item.latency_ms for item in usages) if usages else None
                estimated_cost = sum(item.estimated_cost_usd for item in usages) if usages else None
                await session.execute(
                    text("""
                        INSERT INTO ai_agent_decisions
                          (id, tenant_id, job_id, decision, reason_code,
                           escalation_required, model_calls, provider, model, prompt_tokens,
                           completion_tokens, total_tokens, latency_ms, estimated_cost_usd)
                        VALUES (:id,:tenant,:job,:decision,:reason,:escalation,:calls,:provider,
                                :model,:prompt,:completion,:total,:latency,:cost)
                        ON CONFLICT (tenant_id, job_id) DO UPDATE
                        SET decision=EXCLUDED.decision,reason_code=EXCLUDED.reason_code,
                            escalation_required=EXCLUDED.escalation_required,
                            model_calls=EXCLUDED.model_calls,provider=EXCLUDED.provider,
                            model=EXCLUDED.model,prompt_tokens=EXCLUDED.prompt_tokens,
                            completion_tokens=EXCLUDED.completion_tokens,
                            total_tokens=EXCLUDED.total_tokens,latency_ms=EXCLUDED.latency_ms,
                            estimated_cost_usd=EXCLUDED.estimated_cost_usd,
                            created_at=now()
                    """),
                    {
                        "id": uuid4(), "tenant": claim.tenant_id, "job": claim.id,
                        "decision": result.decision.status.value,
                        "reason": f"decision_{result.decision.status.value}"[:64],
                        "escalation": result.decision.status is DecisionStatus.HUMAN_HANDOFF,
                        "calls": result.agent_calls,
                        "provider": provider, "model": model, "prompt": prompt_tokens,
                        "completion": completion_tokens, "total": total_tokens,
                        "latency": latency_ms, "cost": estimated_cost,
                    },
                )
                if result.draft is not None and auto_eligible:
                    draft_id = await session.scalar(
                        text("SELECT id FROM ai_reply_drafts WHERE incoming_message_id=:incoming"),
                        {"incoming": claim.incoming_message_id},
                    )
                    try:
                        delivery_id = await enqueue_approved_draft(
                            session, tenant_id=claim.tenant_id, draft_id=draft_id,
                            idempotency_key=f"auto:{claim.incoming_message_id}",
                            authorized_by=None, automatic=True,
                        )
                        await session.execute(text("""
                            INSERT INTO audit_events
                              (id,tenant_id,actor_reference,action_type,resource_type,
                               resource_id,outcome,sanitized_metadata)
                            VALUES (:id,:tenant,:actor,'whatsapp.delivery.auto_enqueued',
                                    'whatsapp_outbound_delivery',:resource,'succeeded',
                                    CAST(:metadata AS jsonb))
                        """), {"id": uuid4(), "tenant": claim.tenant_id,
                                 "actor": f"ai_worker:{self.worker_id}",
                                 "resource": str(delivery_id),
                                 "metadata": '{"automatic":true}'})
                    except DeliveryEligibilityError:
                        logger.info("ai_auto_delivery_not_eligible job_id=%s", claim.id)
                if result.decision.status is DecisionStatus.HUMAN_HANDOFF:
                    reason = (
                        f"rule:{result.matched_rule_id}" if result.matched_rule_id
                        else "mandatory_safety"
                    )[:64]
                    await session.execute(text("""
                        UPDATE customer_conversations
                        SET ai_paused=true,ai_pause_reason_code=:reason,
                            summary=COALESCE(:summary,summary),
                            summary_version=summary_version+CASE WHEN :summary IS NULL THEN 0 ELSE 1 END,
                            summary_updated_at=CASE WHEN :summary IS NULL THEN summary_updated_at ELSE now() END,
                            updated_at=now() WHERE id=:conversation
                    """), {"reason": reason, "summary": result.conversation_summary,
                             "conversation": claim.conversation_id})
                unresolved = 1 if result.decision.status is DecisionStatus.CLARIFICATION_NEEDED else 0
                await session.execute(text("""
                    INSERT INTO ai_conversation_graph_state
                      (tenant_id,conversation_id,checkpoint_key,last_intent,
                       unresolved_count,failure_count,last_rule_id,last_summary)
                    VALUES (:tenant,:conversation,:checkpoint,:intent,:unresolved,0,:rule,:summary)
                    ON CONFLICT (tenant_id,conversation_id) DO UPDATE
                    SET checkpoint_key=EXCLUDED.checkpoint_key,last_intent=EXCLUDED.last_intent,
                        unresolved_count=CASE WHEN :unresolved=1
                          THEN LEAST(ai_conversation_graph_state.unresolved_count+1,100) ELSE 0 END,
                        failure_count=0,last_rule_id=EXCLUDED.last_rule_id,
                        last_summary=COALESCE(EXCLUDED.last_summary,ai_conversation_graph_state.last_summary),
                        version=ai_conversation_graph_state.version+1,updated_at=now()
                """), {"tenant": claim.tenant_id, "conversation": claim.conversation_id,
                         "checkpoint": checkpoint_key(claim.tenant_id, claim.conversation_id),
                         "intent": result.intake.intent.value, "unresolved": unresolved,
                         "rule": result.matched_rule_id, "summary": result.conversation_summary})
                await session.execute(
                    text("""
                        UPDATE ai_processing_jobs
                        SET status='completed', completed_at=now(), updated_at=now(),
                            lease_expires_at=NULL, claimed_by=NULL, last_error_code=NULL
                        WHERE id=:job AND status='processing' AND claimed_by=:worker
                    """),
                    {"job": claim.id, "worker": self.worker_id},
                )

    async def _retry_or_fail(
        self, claim: JobClaim, *, error_code: str, retryable: bool
    ) -> None:
        exhausted = not retryable or claim.attempt_count >= claim.maximum_attempts
        delay = min(2 ** claim.attempt_count, 300)
        async with self.session_factory() as session:
            async with session.begin():
                await set_worker_tenant(session, claim.tenant_id)
                await session.execute(
                    text("""
                        UPDATE ai_processing_jobs
                        SET status=:status,
                            available_at=CASE WHEN :exhausted THEN available_at
                                              ELSE now() + make_interval(secs => :delay) END,
                            completed_at=CASE WHEN :exhausted THEN now() ELSE NULL END,
                            lease_expires_at=NULL, claimed_by=NULL,
                            last_error_code=:error_code, updated_at=now()
                        WHERE id=:job AND status='processing' AND claimed_by=:worker
                    """),
                    {
                        "status": "failed" if exhausted else "pending",
                        "exhausted": exhausted,
                        "delay": delay,
                        "job": claim.id,
                        "worker": self.worker_id,
                        "error_code": error_code[:64],
                    },
                )
