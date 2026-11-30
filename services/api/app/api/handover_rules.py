import json
from datetime import datetime
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import text

from app.ai.graph import match_rule
from app.ai.orchestration import classify_intake
from app.ai.schemas import HandoverRule, OrchestrationRequest
from app.api.dependencies import TenantRequestContext, get_tenant_context

router = APIRouter()
MatchType = Literal["intent","keywords","semantic","context","human_request","sensitive","repeated_failure","department"]

RuleAction = Literal[
    "human_handoff",
    "pause_ai",
    "continue_ai",
    "assign_agent",
    "clarification_needed",
    "trigger_workflow",
]

class RuleCreate(BaseModel):
    name: str = Field(min_length=1,max_length=200)
    description: str = Field(default="",max_length=2000)
    enabled: bool = True
    priority: int = Field(ge=1,le=10000)
    match_type: MatchType
    match_conditions: dict[str,object]
    action: RuleAction = "human_handoff"
    target_department: str|None = Field(default=None,max_length=100)

class RuleUpdate(BaseModel):
    expected_version: int = Field(ge=1)
    name: str|None = Field(default=None,min_length=1,max_length=200)
    description: str|None = Field(default=None,max_length=2000)
    enabled: bool|None = None
    priority: int|None = Field(default=None,ge=1,le=10000)
    match_type: MatchType|None = None
    match_conditions: dict[str,object]|None = None
    action: RuleAction|None = None
    target_department: str|None = Field(default=None,max_length=100)

class RuleView(RuleCreate):
    id: UUID; version: int; created_by: UUID; updated_by: UUID
    created_at: datetime; updated_at: datetime

class RuleSimulation(BaseModel):
    message: str = Field(min_length=1,max_length=4096)
    failure_count: int = Field(default=0,ge=0,le=100)

def require_admin(context:TenantRequestContext)->None:
    if context.role!="tenant_admin": raise HTTPException(403,"Tenant administrator required")

async def audit(context:TenantRequestContext,action:str,rule:UUID,metadata:dict)->None:
    await context.session.execute(text("""INSERT INTO audit_events
      (id,tenant_id,actor_reference,action_type,resource_type,resource_id,outcome,sanitized_metadata)
      VALUES (:id,:tenant,:actor,:action,'ai_handover_rule',:rule,'succeeded',CAST(:metadata AS jsonb))"""),
      {"id":uuid4(),"tenant":context.tenant_id,"actor":str(context.identity.user_id),"action":action,"rule":str(rule),"metadata":json.dumps(metadata)})

@router.get("/tenants/{tenant_id}/ai/handover-rules",response_model=list[RuleView])
async def list_rules(context:TenantRequestContext=Depends(get_tenant_context)):
    require_admin(context)
    rows=(await context.session.execute(text("""SELECT id,name,description,enabled,priority,match_type,
      match_conditions,action,target_department,version,created_by,updated_by,created_at,updated_at
      FROM ai_handover_rules ORDER BY priority,id LIMIT 500"""))).mappings()
    return [RuleView(**row) for row in rows]

@router.post("/tenants/{tenant_id}/ai/handover-rules",response_model=RuleView,status_code=status.HTTP_201_CREATED)
async def create_rule(payload:RuleCreate,context:TenantRequestContext=Depends(get_tenant_context)):
    require_admin(context); rule=uuid4()
    row=(await context.session.execute(text("""INSERT INTO ai_handover_rules
      (id,tenant_id,name,description,enabled,priority,match_type,match_conditions,action,target_department,created_by,updated_by)
      VALUES (:id,:tenant,:name,:description,:enabled,:priority,:match_type,CAST(:conditions AS jsonb),:action,:department,:actor,:actor)
      RETURNING id,name,description,enabled,priority,match_type,match_conditions,action,target_department,version,created_by,updated_by,created_at,updated_at"""),
      {"id":rule,"tenant":context.tenant_id,"conditions":json.dumps(payload.match_conditions),"department":payload.target_department,"actor":context.identity.user_id,**payload.model_dump(exclude={"match_conditions","target_department"})})).mappings().one()
    await audit(context,"ai.handover_rule.created",rule,{"priority":payload.priority,"match_type":payload.match_type})
    return RuleView(**row)

@router.patch("/tenants/{tenant_id}/ai/handover-rules/{rule_id}",response_model=RuleView)
async def update_rule(rule_id:UUID,payload:RuleUpdate,context:TenantRequestContext=Depends(get_tenant_context)):
    require_admin(context)
    current=(await context.session.execute(text("SELECT * FROM ai_handover_rules WHERE id=:id"),{"id":rule_id})).mappings().one_or_none()
    if current is None: raise HTTPException(404,"Handover rule not found")
    values=dict(current); values.update(payload.model_dump(exclude={"expected_version"},exclude_unset=True))
    row=(await context.session.execute(text("""UPDATE ai_handover_rules SET name=:name,description=:description,
      enabled=:enabled,priority=:priority,match_type=:match_type,match_conditions=CAST(:conditions AS jsonb),
      action=:action,target_department=:department,updated_by=:actor,version=version+1,updated_at=now()
      WHERE id=:id AND version=:expected RETURNING id,name,description,enabled,priority,match_type,
      match_conditions,action,target_department,version,created_by,updated_by,created_at,updated_at"""),
      {"id":rule_id,"expected":payload.expected_version,"name":values["name"],"description":values["description"],"enabled":values["enabled"],"priority":values["priority"],"match_type":values["match_type"],"conditions":json.dumps(values["match_conditions"]),"action":values["action"],"department":values["target_department"],"actor":context.identity.user_id})).mappings().one_or_none()
    if row is None: raise HTTPException(409,"Handover rule is stale")
    await audit(context,"ai.handover_rule.updated",rule_id,{"version":row["version"],"enabled":row["enabled"]})
    return RuleView(**row)

@router.delete("/tenants/{tenant_id}/ai/handover-rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_rule(rule_id: UUID, context: TenantRequestContext = Depends(get_tenant_context)):
    require_admin(context)
    deleted = await context.session.execute(
        text("DELETE FROM ai_handover_rules WHERE id=:id RETURNING id"), {"id": rule_id}
    )
    if deleted.rowcount == 0:
        raise HTTPException(404, "Handover rule not found")
    await audit(context, "ai.handover_rule.deleted", rule_id, {})
    return None

@router.post("/tenants/{tenant_id}/ai/handover-rules/simulate")
async def simulate_rules(payload:RuleSimulation,context:TenantRequestContext=Depends(get_tenant_context)):
    require_admin(context)
    rows=(await context.session.execute(text("""SELECT id,name,priority,match_type,match_conditions,action,target_department
      FROM ai_handover_rules WHERE enabled ORDER BY priority,id"""))).mappings().all()
    request=OrchestrationRequest(tenant_id=context.tenant_id,conversation_id=uuid4(),incoming_message_id=uuid4(),provider_message_id="simulation",text=payload.message,failure_count=payload.failure_count)
    intake=classify_intake(payload.message)
    matched=next((HandoverRule(**row) for row in rows if match_rule(HandoverRule(**row),request,intake)),None)
    return {"intent":intake.intent.value,"matched":matched is not None,"rule_id":matched.id if matched else None,"rule_name":matched.name if matched else None,"action":matched.action if matched else "continue_ai"}

@router.get("/tenants/{tenant_id}/ai/handover-rules/audit")
async def rule_audit(context:TenantRequestContext=Depends(get_tenant_context)):
    require_admin(context)
    rows=(await context.session.execute(text("""SELECT action_type,resource_id,actor_reference,sanitized_metadata,occurred_at
      FROM audit_events WHERE resource_type='ai_handover_rule' ORDER BY occurred_at DESC LIMIT 200"""))).mappings().all()
    return [dict(row) for row in rows]
