import uuid

from fastapi import APIRouter, Query

from app.core.dependencies import DatabaseSession
from app.core.tenant_context import TenantSupervisorContext
from app.schemas.employee import EmployeeListResponse, EmployeeRead, EmployeeUpdate
from app.services.employee import EmployeeService


router = APIRouter(
    prefix="/employees",
    tags=["employees"],
)


@router.get("", response_model=EmployeeListResponse)
async def list_employees(
    auth_context: TenantSupervisorContext,
    session: DatabaseSession,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    search: str | None = Query(default=None, max_length=120),
) -> EmployeeListResponse:
    service = EmployeeService(session)
    employees, total = await service.list_employees(
        tenant_id=auth_context.tenant.id,
        page=page,
        page_size=page_size,
        search=search,
    )
    return EmployeeListResponse(
        employees=employees,
        page=page,
        page_size=page_size,
        total=total,
        total_pages=max(1, (total + page_size - 1) // page_size),
        generated_at=service._now(),
    )


@router.patch("/{membership_id}", response_model=EmployeeRead)
async def update_employee(
    membership_id: uuid.UUID,
    payload: EmployeeUpdate,
    auth_context: TenantSupervisorContext,
    session: DatabaseSession,
) -> EmployeeRead:
    return await EmployeeService(session).update_employee(
        tenant_id=auth_context.tenant.id,
        membership_id=membership_id,
        actor_user_id=auth_context.user.id,
        actor_role=auth_context.role,
        payload=payload,
    )
