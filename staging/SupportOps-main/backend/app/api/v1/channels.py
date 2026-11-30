from __future__ import annotations

import uuid

from fastapi import APIRouter, status

from app.core.dependencies import DatabaseSession
from app.core.tenant_context import (
    TenantAdministratorContext,
    TenantStaffContext,
)
from app.schemas.support_channel import (
    SupportChannelConnectResponse,
    SupportChannelCreate,
    SupportChannelDisconnectResponse,
    SupportChannelRead,
    SupportChannelUpdate,
)
from app.services.support_channel import SupportChannelService


router = APIRouter(
    prefix="/channels",
    tags=["Support Channels"],
)


@router.get(
    "",
    response_model=list[SupportChannelRead],
)
async def list_channels(
    auth_context: TenantStaffContext,
    session: DatabaseSession,
) -> list[SupportChannelRead]:
    return await SupportChannelService(session).list_channels(
        tenant=auth_context.tenant,
    )


@router.post(
    "",
    response_model=SupportChannelRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_channel(
    payload: SupportChannelCreate,
    auth_context: TenantAdministratorContext,
    session: DatabaseSession,
) -> SupportChannelRead:
    return await SupportChannelService(session).create_channel(
        tenant=auth_context.tenant,
        payload=payload,
    )


@router.get(
    "/{channel_id}",
    response_model=SupportChannelRead,
)
async def get_channel(
    channel_id: uuid.UUID,
    auth_context: TenantStaffContext,
    session: DatabaseSession,
) -> SupportChannelRead:
    return await SupportChannelService(session).get_channel(
        tenant=auth_context.tenant,
        channel_id=channel_id,
    )


@router.patch(
    "/{channel_id}",
    response_model=SupportChannelRead,
)
async def update_channel(
    channel_id: uuid.UUID,
    payload: SupportChannelUpdate,
    auth_context: TenantAdministratorContext,
    session: DatabaseSession,
) -> SupportChannelRead:
    return await SupportChannelService(session).update_channel(
        tenant=auth_context.tenant,
        channel_id=channel_id,
        payload=payload,
    )


@router.post(
    "/{channel_id}/connect",
    response_model=SupportChannelConnectResponse,
)
async def connect_channel(
    channel_id: uuid.UUID,
    auth_context: TenantAdministratorContext,
    session: DatabaseSession,
) -> SupportChannelConnectResponse:
    channel = await SupportChannelService(session).connect_channel(
        tenant=auth_context.tenant,
        channel_id=channel_id,
    )
    return SupportChannelConnectResponse(channel=channel)


@router.post(
    "/{channel_id}/disconnect",
    response_model=SupportChannelDisconnectResponse,
)
async def disconnect_channel(
    channel_id: uuid.UUID,
    auth_context: TenantAdministratorContext,
    session: DatabaseSession,
) -> SupportChannelDisconnectResponse:
    channel = await SupportChannelService(session).disconnect_channel(
        tenant=auth_context.tenant,
        channel_id=channel_id,
    )
    return SupportChannelDisconnectResponse(channel=channel)
