from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.support_channel import SupportChannelStatus, SupportChannelType


class SupportChannelCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: SupportChannelType
    name: str = Field(min_length=2, max_length=255)
    is_primary: bool = False
    is_enabled: bool = True
    external_account_id: str | None = Field(default=None, max_length=255)
    external_account_name: str | None = Field(default=None, max_length=255)
    configuration: dict[str, object] = Field(default_factory=dict)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        normalized = " ".join(value.strip().split())
        if len(normalized) < 2:
            raise ValueError("Channel name must contain at least 2 characters.")
        return normalized


class SupportChannelUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=255)
    is_primary: bool | None = None
    is_enabled: bool | None = None
    external_account_id: str | None = Field(default=None, max_length=255)
    external_account_name: str | None = Field(default=None, max_length=255)
    configuration: dict[str, object] | None = None

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = " ".join(value.strip().split())
        if len(normalized) < 2:
            raise ValueError("Channel name must contain at least 2 characters.")
        return normalized


class SupportChannelRead(BaseModel):
    id: UUID
    tenant_id: UUID
    type: SupportChannelType
    name: str
    display_name: str
    public_identifier: str
    status: SupportChannelStatus
    is_primary: bool
    is_enabled: bool
    external_account_id: str | None
    external_account_name: str | None
    configuration: dict[str, object]
    connected_at: datetime | None
    disconnected_at: datetime | None
    last_health_check_at: datetime | None
    last_error: str | None
    health: str
    ai_eligible: bool
    ai_block_reason: str | None
    entitlement_available: bool
    entitlement_block_reason: str | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True, use_enum_values=True)


class SupportChannelConnectResponse(BaseModel):
    channel: SupportChannelRead


class SupportChannelDisconnectResponse(BaseModel):
    channel: SupportChannelRead
