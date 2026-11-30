import json
from datetime import datetime
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import text

from app.api.dependencies import TenantRequestContext, get_tenant_context

router = APIRouter()


class DraftAction(BaseModel):
    expected_version: int = Field(ge=1)
    edited_body: str | None = Field(default=None, min_length=1, max_length=2000)
    reason_code: str = Field(default="reviewed", pattern=r"^[a-z0-9_]{2,64}$")


class DraftView(BaseModel):
    id: UUID
    conversation_id: UUID
    incoming_message_id: UUID
    draft_body: str
    approval_status: str
    version: int
    reviewed_by: UUID | None
    reviewed_at: datetime | None
    review_reason_code: str | None
    created_at: datetime
    updated_at: datetime


class ContextMessage(BaseModel):
    id: UUID
    direction: str
    body: str | None
    occurred_at: datetime


class DraftContext(BaseModel):
    draft: DraftView
    conversation_summary: str | None
    messages: list[ContextMessage]


class HandoffRequest(BaseModel):
    agent_user_id: UUID
    reason_code: str = Field(pattern=r"^[a-z0-9_]{2,64}$")


class ResumeRequest(BaseModel):
    reason_code: str = Field(default="human_handoff_completed", pattern=r"^[a-z0-9_]{2,64}$")


class SummaryRequest(BaseModel):
    expected_version: int = Field(ge=0)
    summary: str = Field(min_length=1, max_length=4000)


async def _audit(
    context: TenantRequestContext, action: str, resource_type: str,
    resource_id: UUID, metadata: dict,
) -> None:
    await context.session.execute(text("""
        INSERT INTO audit_events
          (id,tenant_id,actor_reference,action_type,resource_type,resource_id,
           outcome,sanitized_metadata)
        VALUES (:id,:tenant,:actor,:action,:type,:resource,'succeeded',CAST(:metadata AS jsonb))
    """), {"id": uuid4(), "tenant": context.tenant_id,
             "actor": str(context.identity.user_id), "action": action,
             "type": resource_type, "resource": str(resource_id),
             "metadata": json.dumps(metadata)})


async def _conversation(context: TenantRequestContext, conversation_id: UUID):
    row = (
        await context.session.execute(text("""
            SELECT id,assigned_agent_id,ai_paused,ai_pause_reason_code,
                   summary,summary_version
            FROM customer_conversations WHERE id=:id FOR UPDATE
        """), {"id": conversation_id})
    ).mappings().one_or_none()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation not found")
    return row


def _require_assigned_or_admin(context: TenantRequestContext, assigned: UUID | None) -> None:
    if context.role != "tenant_admin" and assigned != context.identity.user_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Conversation assignment required")


async def _draft(context: TenantRequestContext, draft_id: UUID):
    row = (
        await context.session.execute(text("""
            SELECT draft.id,draft.conversation_id,draft.incoming_message_id,
                   draft.draft_body,draft.approval_status,draft.version,
                   draft.reviewed_by,draft.reviewed_at,draft.review_reason_code,
                   draft.created_at,draft.updated_at,draft.job_id,
                   conversation.assigned_agent_id,conversation.summary
            FROM ai_reply_drafts AS draft
            JOIN customer_conversations AS conversation
              ON conversation.tenant_id=draft.tenant_id
             AND conversation.id=draft.conversation_id
            WHERE draft.id=:id
        """), {"id": draft_id})
    ).mappings().one_or_none()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "AI draft not found")
    _require_assigned_or_admin(context, row["assigned_agent_id"])
    return row


@router.get("/tenants/{tenant_id}/ai/drafts", response_model=list[DraftView])
async def list_drafts(
    approval_status: Literal["pending", "approved", "rejected", "regeneration_requested", "escalated"] = Query(default="pending"),
    context: TenantRequestContext = Depends(get_tenant_context),
) -> list[DraftView]:
    rows = (
        await context.session.execute(text("""
            SELECT draft.id,draft.conversation_id,draft.incoming_message_id,
                   draft.draft_body,draft.approval_status,draft.version,
                   draft.reviewed_by,draft.reviewed_at,draft.review_reason_code,
                   draft.created_at,draft.updated_at
            FROM ai_reply_drafts AS draft
            JOIN customer_conversations AS conversation
              ON conversation.tenant_id=draft.tenant_id
             AND conversation.id=draft.conversation_id
            WHERE draft.approval_status=:status
              AND (:is_admin OR conversation.assigned_agent_id=:actor)
            ORDER BY draft.created_at
            LIMIT 200
        """), {"status": approval_status,
                 "is_admin": context.role == "tenant_admin",
                 "actor": context.identity.user_id})
    ).mappings()
    return [DraftView(**row) for row in rows]


@router.get("/tenants/{tenant_id}/ai/drafts/{draft_id}/context", response_model=DraftContext)
async def view_draft_context(
    draft_id: UUID, context: TenantRequestContext = Depends(get_tenant_context),
) -> DraftContext:
    draft = await _draft(context, draft_id)
    messages = (
        await context.session.execute(text("""
            SELECT id,direction,body,occurred_at FROM conversation_messages
            WHERE conversation_id=:conversation
            ORDER BY occurred_at DESC,created_at DESC LIMIT 20
        """), {"conversation": draft["conversation_id"]})
    ).mappings().all()
    public = {key: draft[key] for key in DraftView.model_fields}
    return DraftContext(
        draft=DraftView(**public), conversation_summary=draft["summary"],
        messages=[ContextMessage(**row) for row in reversed(messages)],
    )


async def _review(
    context: TenantRequestContext, draft_id: UUID, payload: DraftAction,
    *, target: str, action: str,
) -> DraftView:
    current = await _draft(context, draft_id)
    body = payload.edited_body or current["draft_body"]
    row = (
        await context.session.execute(text("""
            UPDATE ai_reply_drafts
            SET draft_body=:body,approval_status=:target,version=version+1,
                reviewed_by=:actor,reviewed_at=now(),review_reason_code=:reason,
                updated_at=now()
            WHERE id=:id AND version=:expected AND approval_status='pending'
            RETURNING id,conversation_id,incoming_message_id,draft_body,
                      approval_status,version,reviewed_by,reviewed_at,
                      review_reason_code,created_at,updated_at
        """), {"id": draft_id, "expected": payload.expected_version,
                 "body": body, "target": target,
                 "actor": context.identity.user_id, "reason": payload.reason_code})
    ).mappings().one_or_none()
    if row is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Draft review conflict")
    await _audit(context, action, "ai_reply_draft", draft_id,
                 {"version": row["version"], "reason_code": payload.reason_code,
                  "edited": payload.edited_body is not None})
    return DraftView(**row)


@router.post("/tenants/{tenant_id}/ai/drafts/{draft_id}/approve", response_model=DraftView)
async def approve_draft(
    draft_id: UUID, payload: DraftAction,
    context: TenantRequestContext = Depends(get_tenant_context),
) -> DraftView:
    return await _review(context, draft_id, payload, target="approved", action="ai.draft.approved")


@router.post("/tenants/{tenant_id}/ai/drafts/{draft_id}/reject", response_model=DraftView)
async def reject_draft(
    draft_id: UUID, payload: DraftAction,
    context: TenantRequestContext = Depends(get_tenant_context),
) -> DraftView:
    return await _review(context, draft_id, payload, target="rejected", action="ai.draft.rejected")


@router.post("/tenants/{tenant_id}/ai/drafts/{draft_id}/regenerate", response_model=DraftView)
async def regenerate_draft(
    draft_id: UUID, payload: DraftAction,
    context: TenantRequestContext = Depends(get_tenant_context),
) -> DraftView:
    current = await _draft(context, draft_id)
    row = await _review(
        context, draft_id, payload, target="regeneration_requested",
        action="ai.draft.regeneration_requested",
    )
    reset = await context.session.execute(text("""
        UPDATE ai_processing_jobs
        SET status='pending',attempt_count=0,available_at=now(),completed_at=NULL,
            claimed_by=NULL,lease_expires_at=NULL,last_error_code=NULL,updated_at=now()
        WHERE id=:job AND status IN ('completed','failed')
    """), {"job": current["job_id"]})
    if reset.rowcount != 1:
        raise HTTPException(status.HTTP_409_CONFLICT, "AI job cannot be regenerated")
    return row


@router.post("/tenants/{tenant_id}/ai/drafts/{draft_id}/escalate", response_model=DraftView)
async def escalate_draft(
    draft_id: UUID, payload: DraftAction,
    context: TenantRequestContext = Depends(get_tenant_context),
) -> DraftView:
    current = await _draft(context, draft_id)
    row = await _review(
        context, draft_id, payload, target="escalated", action="ai.draft.escalated"
    )
    await context.session.execute(text("""
        UPDATE customer_conversations SET ai_paused=true,
            ai_pause_reason_code=:reason,updated_at=now() WHERE id=:conversation
    """), {"reason": payload.reason_code,
             "conversation": current["conversation_id"]})
    return row


@router.post("/tenants/{tenant_id}/messaging/conversations/{conversation_id}/handoff")
async def start_handoff(
    conversation_id: UUID, payload: HandoffRequest,
    context: TenantRequestContext = Depends(get_tenant_context),
) -> dict[str, object]:
    if context.role != "tenant_admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Tenant administrator required")
    await _conversation(context, conversation_id)
    active = await context.session.scalar(text("""
        SELECT 1 FROM tenant_memberships
        WHERE user_id=:agent AND status='active'
    """), {"agent": payload.agent_user_id})
    if active is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Agent is not active")
    await context.session.execute(text("""
        UPDATE customer_conversations
        SET assigned_agent_id=:agent,ai_paused=true,ai_pause_reason_code=:reason,
            updated_at=now() WHERE id=:conversation
    """), {"agent": payload.agent_user_id, "reason": payload.reason_code,
             "conversation": conversation_id})
    await _audit(context, "ai.handoff.started", "customer_conversation", conversation_id,
                 {"agent_user_id": str(payload.agent_user_id), "reason_code": payload.reason_code})
    return {"status": "human_owned", "ai_paused": True}


@router.post("/tenants/{tenant_id}/messaging/conversations/{conversation_id}/resume-ai")
async def resume_ai(
    conversation_id: UUID, payload: ResumeRequest,
    context: TenantRequestContext = Depends(get_tenant_context),
) -> dict[str, object]:
    conversation = await _conversation(context, conversation_id)
    _require_assigned_or_admin(context, conversation["assigned_agent_id"])
    await context.session.execute(text("""
        UPDATE customer_conversations
        SET assigned_agent_id=NULL,ai_paused=false,ai_pause_reason_code=NULL,updated_at=now()
        WHERE id=:conversation AND ai_paused
    """), {"conversation": conversation_id})
    await _audit(context, "ai.handoff.ended", "customer_conversation", conversation_id,
                 {"reason_code": payload.reason_code})
    return {"status": "ai_resumed", "ai_paused": False}


@router.patch("/tenants/{tenant_id}/messaging/conversations/{conversation_id}/summary")
async def update_summary(
    conversation_id: UUID, payload: SummaryRequest,
    context: TenantRequestContext = Depends(get_tenant_context),
) -> dict[str, object]:
    conversation = await _conversation(context, conversation_id)
    _require_assigned_or_admin(context, conversation["assigned_agent_id"])
    version = await context.session.scalar(text("""
        UPDATE customer_conversations
        SET summary=:summary,summary_version=summary_version+1,
            summary_updated_at=now(),updated_at=now()
        WHERE id=:conversation AND summary_version=:expected
        RETURNING summary_version
    """), {"summary": payload.summary, "conversation": conversation_id,
             "expected": payload.expected_version})
    if version is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Conversation summary is stale")
    await _audit(context, "ai.conversation_summary.updated", "customer_conversation",
                 conversation_id, {"version": version})
    return {"status": "updated", "version": version}
