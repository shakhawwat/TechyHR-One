import json
from datetime import datetime
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.api.dependencies import TenantRequestContext, get_tenant_context

router = APIRouter()

KnowledgeCategory = Literal[
    "company_profile", "product_service", "faq", "pricing_policy",
    "support_procedure", "escalation_rule", "general_company_information",
]


class KnowledgeCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    category: KnowledgeCategory
    content: str = Field(min_length=1, max_length=4000)
    source_reference: str = Field(min_length=1, max_length=500)


class KnowledgeUpdate(BaseModel):
    expected_version: int = Field(ge=1)
    title: str | None = Field(default=None, min_length=1, max_length=200)
    category: KnowledgeCategory | None = None
    content: str | None = Field(default=None, min_length=1, max_length=4000)
    source_reference: str | None = Field(default=None, min_length=1, max_length=500)


class VersionRequest(BaseModel):
    expected_version: int = Field(ge=1)


class KnowledgeView(BaseModel):
    id: UUID
    title: str
    category: str
    content: str
    source_reference: str
    approval_status: str
    approved: bool
    active: bool
    version: int
    approved_by: UUID | None
    approved_at: datetime | None
    created_at: datetime
    updated_at: datetime


def _require_admin(context: TenantRequestContext) -> None:
    if context.role != "tenant_admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Tenant administrator required")


async def _audit(
    context: TenantRequestContext, action: str, resource_id: UUID, metadata: dict
) -> None:
    await context.session.execute(
        text("""
            INSERT INTO audit_events
              (id,tenant_id,actor_reference,action_type,resource_type,resource_id,
               outcome,sanitized_metadata)
            VALUES (:id,:tenant,:actor,:action,'ai_knowledge_item',:resource,
                    'succeeded',CAST(:metadata AS jsonb))
        """),
        {"id": uuid4(), "tenant": context.tenant_id,
         "actor": str(context.identity.user_id), "action": action,
         "resource": str(resource_id), "metadata": json.dumps(metadata)},
    )


async def _item(context: TenantRequestContext, item_id: UUID):
    row = (
        await context.session.execute(
            text("""
                SELECT id,title,category,content,source_reference,approval_status,
                       approved,active,version,approved_by,approved_at,created_at,updated_at
                FROM ai_knowledge_items WHERE id=:id
            """), {"id": item_id},
        )
    ).mappings().one_or_none()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Knowledge item not found")
    return row


@router.get("/tenants/{tenant_id}/ai/knowledge", response_model=list[KnowledgeView])
async def list_knowledge(
    context: TenantRequestContext = Depends(get_tenant_context),
) -> list[KnowledgeView]:
    _require_admin(context)
    rows = (
        await context.session.execute(text("""
            SELECT id,title,category,content,source_reference,approval_status,
                   approved,active,version,approved_by,approved_at,created_at,updated_at
            FROM ai_knowledge_items ORDER BY updated_at DESC,id LIMIT 500
        """))
    ).mappings()
    return [KnowledgeView(**row) for row in rows]


@router.post(
    "/tenants/{tenant_id}/ai/knowledge", response_model=KnowledgeView,
    status_code=status.HTTP_201_CREATED,
)
async def create_knowledge(
    payload: KnowledgeCreate,
    context: TenantRequestContext = Depends(get_tenant_context),
) -> KnowledgeView:
    _require_admin(context)
    item_id = uuid4()
    try:
        row = (
            await context.session.execute(text("""
                INSERT INTO ai_knowledge_items
                  (id,tenant_id,title,category,content,source_reference,
                   approval_status,approved,active)
                VALUES (:id,:tenant,:title,:category,:content,:source_reference,'draft',false,true)
                RETURNING id,title,category,content,source_reference,approval_status,
                          approved,active,version,approved_by,approved_at,created_at,updated_at
            """), {"id": item_id, "tenant": context.tenant_id, **payload.model_dump()})
        ).mappings().one()
    except IntegrityError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, "Knowledge source already exists") from exc
    await _audit(context, "ai.knowledge.created", item_id, {"category": payload.category})
    return KnowledgeView(**row)


@router.patch("/tenants/{tenant_id}/ai/knowledge/{item_id}", response_model=KnowledgeView)
async def update_knowledge(
    item_id: UUID, payload: KnowledgeUpdate,
    context: TenantRequestContext = Depends(get_tenant_context),
) -> KnowledgeView:
    _require_admin(context)
    current = await _item(context, item_id)
    changes = payload.model_dump(exclude={"expected_version"}, exclude_none=True)
    if not changes:
        return KnowledgeView(**current)
    values = dict(current)
    values.update(changes)
    try:
        row = (
            await context.session.execute(text("""
                UPDATE ai_knowledge_items
                SET title=:title,category=:category,content=:content,
                    source_reference=:source_reference,approval_status='draft',approved=false,
                    approved_by=NULL,approved_at=NULL,version=version+1,updated_at=now()
                WHERE id=:id AND version=:expected
                RETURNING id,title,category,content,source_reference,approval_status,
                          approved,active,version,approved_by,approved_at,created_at,updated_at
            """), {"id": item_id, "expected": payload.expected_version,
                     "title": values["title"], "category": values["category"],
                     "content": values["content"], "source_reference": values["source_reference"]})
        ).mappings().one_or_none()
    except IntegrityError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, "Knowledge source already exists") from exc
    if row is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Knowledge item is stale")
    await _audit(context, "ai.knowledge.updated", item_id, {"version": row["version"]})
    return KnowledgeView(**row)


@router.post("/tenants/{tenant_id}/ai/knowledge/{item_id}/approve", response_model=KnowledgeView)
async def approve_knowledge(
    item_id: UUID, payload: VersionRequest,
    context: TenantRequestContext = Depends(get_tenant_context),
) -> KnowledgeView:
    _require_admin(context)
    row = (
        await context.session.execute(text("""
            UPDATE ai_knowledge_items
            SET approval_status='approved',approved=true,approved_by=:actor,
                approved_at=now(),version=version+1,updated_at=now()
            WHERE id=:id AND version=:expected AND active AND approval_status<>'approved'
            RETURNING id,title,category,content,source_reference,approval_status,
                      approved,active,version,approved_by,approved_at,created_at,updated_at
        """), {"id": item_id, "expected": payload.expected_version,
                 "actor": context.identity.user_id})
    ).mappings().one_or_none()
    if row is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Knowledge approval conflict")
    await _audit(context, "ai.knowledge.approved", item_id, {"version": row["version"]})
    return KnowledgeView(**row)


@router.post("/tenants/{tenant_id}/ai/knowledge/{item_id}/deactivate", response_model=KnowledgeView)
async def deactivate_knowledge(
    item_id: UUID, payload: VersionRequest,
    context: TenantRequestContext = Depends(get_tenant_context),
) -> KnowledgeView:
    _require_admin(context)
    row = (
        await context.session.execute(text("""
            UPDATE ai_knowledge_items
            SET active=false,version=version+1,updated_at=now()
            WHERE id=:id AND version=:expected AND active
            RETURNING id,title,category,content,source_reference,approval_status,
                      approved,active,version,approved_by,approved_at,created_at,updated_at
        """), {"id": item_id, "expected": payload.expected_version})
    ).mappings().one_or_none()
    if row is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Knowledge deactivation conflict")
    await _audit(context, "ai.knowledge.deactivated", item_id, {"version": row["version"]})
    return KnowledgeView(**row)


@router.post("/tenants/{tenant_id}/ai/knowledge/{item_id}/reject", response_model=KnowledgeView)
async def reject_knowledge(
    item_id: UUID, payload: VersionRequest,
    context: TenantRequestContext = Depends(get_tenant_context),
) -> KnowledgeView:
    _require_admin(context)
    row = (
        await context.session.execute(text("""
            UPDATE ai_knowledge_items
            SET approval_status='rejected',approved=false,approved_by=NULL,
                approved_at=NULL,version=version+1,updated_at=now()
            WHERE id=:id AND version=:expected AND approval_status<>'rejected'
            RETURNING id,title,category,content,source_reference,approval_status,
                      approved,active,version,approved_by,approved_at,created_at,updated_at
        """), {"id": item_id, "expected": payload.expected_version})
    ).mappings().one_or_none()
    if row is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Knowledge rejection conflict")
    await _audit(context, "ai.knowledge.rejected", item_id, {"version": row["version"]})
    return KnowledgeView(**row)
