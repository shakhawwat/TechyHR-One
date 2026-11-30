from app.api.v1 import ai
from app.api.v1 import agent_runs
from app.api.v1 import analytics
from app.api.v1 import approvals
from app.api.v1 import dashboard
from app.api.v1 import evaluations
from app.api.v1 import handoff_policy
from app.api.v1 import knowledge
from app.api.v1 import platform
from app.api.v1 import realtime
from app.api.v1 import traces
from app.api.v1 import simulations
from fastapi import APIRouter

from app.api.v1.auth import router as auth_router
from app.api.v1.assignments import router as assignments_router
from app.api.v1.conversations import router as conversations_router
from app.api.v1.channels import router as channels_router
from app.api.v1.customer_portal import router as customer_portal_router
from app.api.v1.customers import router as customers_router
from app.api.v1.employees import router as employees_router
from app.api.v1.health import router as health_router
from app.api.v1.messages import router as messages_router
from app.api.v1.memory import router as memory_router
from app.api.v1.notifications import router as notifications_router
from app.api.v1.orders import router as orders_router
from app.api.v1.staff_invitations import router as staff_invitations_router
from app.api.v1.support import router as support_router
from app.api.v1.tickets import router as tickets_router
from app.api.v1.ticket_lifecycle import router as ticket_lifecycle_router
from app.api.v1.users import router as users_router
from app.api.v1.storage import router as storage_router
from app.api.v1.workspaces import router as workspaces_router

# Newly integrated omnichannel, ecommerce, courier, automations, and inbox routers
from app.api.v1.omnichannel import router as omnichannel_router
from app.api.v1.ecommerce import router as ecommerce_router
from app.api.v1.courier import router as courier_router
from app.api.v1.automations import router as automations_router
from app.api.v1.inbox import router as inbox_router


api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(auth_router)
api_router.include_router(assignments_router)
api_router.include_router(notifications_router)
api_router.include_router(users_router)
api_router.include_router(staff_invitations_router)
api_router.include_router(employees_router)
api_router.include_router(workspaces_router)
api_router.include_router(channels_router)
api_router.include_router(customers_router)
api_router.include_router(customer_portal_router)
api_router.include_router(orders_router)
api_router.include_router(support_router)
api_router.include_router(tickets_router)
api_router.include_router(ticket_lifecycle_router)
api_router.include_router(conversations_router)
api_router.include_router(messages_router)
api_router.include_router(memory_router)
api_router.include_router(agent_runs.router)
api_router.include_router(approvals.router)
api_router.include_router(ai.router)
api_router.include_router(handoff_policy.router)
api_router.include_router(analytics.router)
api_router.include_router(dashboard.router)
api_router.include_router(traces.router)
api_router.include_router(evaluations.router)
api_router.include_router(knowledge.router)
api_router.include_router(simulations.router)
api_router.include_router(realtime.router)
api_router.include_router(storage_router)
api_router.include_router(platform.router)

# Include Omnichannel, E-commerce, Courier, Automation Builder & Unified Inbox
api_router.include_router(omnichannel_router)
api_router.include_router(ecommerce_router)
api_router.include_router(courier_router)
api_router.include_router(automations_router)
api_router.include_router(inbox_router)
