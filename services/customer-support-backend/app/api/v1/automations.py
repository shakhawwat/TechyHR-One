import uuid
from typing import Annotated, Any, Dict, List, Optional
from pydantic import BaseModel, Field
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc

from app.core.database import get_db_session
from app.core.tenant_context import TenantAuthContext
from app.models.automations import AutomationRule, AutomationExecution
from app.services.automation_engine import AutomationEngine

router = APIRouter(
    prefix="/automations",
    tags=["Automation Builder"],
)

DatabaseSession = Annotated[AsyncSession, Depends(get_db_session)]

class AutomationRuleCreate(BaseModel):
    name: str
    description: Optional[str] = None
    trigger_type: str
    trigger_config: Dict[str, Any] = Field(default_factory=dict)
    conditions: List[Dict[str, Any]] = Field(default_factory=list)
    actions: List[Dict[str, Any]] = Field(default_factory=list)
    priority: int = 10
    is_enabled: bool = True

class AutomationRuleUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    trigger_type: Optional[str] = None
    trigger_config: Optional[Dict[str, Any]] = None
    conditions: Optional[List[Dict[str, Any]]] = None
    actions: Optional[List[Dict[str, Any]]] = None
    priority: Optional[int] = None
    is_enabled: Optional[bool] = None

class SimulationRequest(BaseModel):
    rule_id: Optional[uuid.UUID] = None
    trigger_type: str
    trigger_payload: Dict[str, Any]
    conditions: Optional[List[Dict[str, Any]]] = None
    actions: Optional[List[Dict[str, Any]]] = None

@router.get("/rules")
async def list_rules(
    auth_context: TenantAuthContext,
    db: DatabaseSession,
):
    stmt = (
        select(AutomationRule)
        .where(AutomationRule.tenant_id == auth_context.tenant.id)
        .order_by(AutomationRule.priority.asc(), AutomationRule.created_at.desc())
    )
    result = await db.execute(stmt)
    rules = result.scalars().all()
    return rules

@router.post("/rules", status_code=status.HTTP_201_CREATED)
async def create_rule(
    payload: AutomationRuleCreate,
    auth_context: TenantAuthContext,
    db: DatabaseSession,
):
    rule = AutomationRule(
        tenant_id=auth_context.tenant.id,
        name=payload.name,
        description=payload.description,
        trigger_type=payload.trigger_type,
        trigger_config=payload.trigger_config,
        conditions=payload.conditions,
        actions=payload.actions,
        priority=payload.priority,
        is_enabled=payload.is_enabled,
        created_by_id=auth_context.user.id,
    )
    db.add(rule)
    await db.commit()
    await db.refresh(rule)
    return rule

@router.post("/simulate")
async def simulate_rule(
    payload: SimulationRequest,
    auth_context: TenantAuthContext,
    db: DatabaseSession,
):
    engine = AutomationEngine(db)
    if payload.rule_id:
        stmt = select(AutomationRule).where(
            AutomationRule.id == payload.rule_id,
            AutomationRule.tenant_id == auth_context.tenant.id,
        )
        res = await db.execute(stmt)
        rule = res.scalar_one_or_none()
        if not rule:
            raise HTTPException(status_code=404, detail="Rule not found for simulation")
        conditions = rule.conditions
        actions = rule.actions
    else:
        conditions = payload.conditions or []
        actions = payload.actions or []

    matches = True
    if conditions:
        matches = engine._evaluate_conditions(conditions, payload.trigger_payload)

    return {
        "trigger_type": payload.trigger_type,
        "conditions_evaluated": conditions,
        "conditions_matched": matches,
        "simulated_actions": actions if matches else [],
        "status": "matched" if matches else "skipped",
    }

@router.get("/executions")
async def list_executions(
    auth_context: TenantAuthContext,
    db: DatabaseSession,
    limit: int = 50,
):
    stmt = (
        select(AutomationExecution)
        .where(AutomationExecution.tenant_id == auth_context.tenant.id)
        .order_by(desc(AutomationExecution.created_at))
        .limit(limit)
    )
    result = await db.execute(stmt)
    executions = result.scalars().all()
    return executions
