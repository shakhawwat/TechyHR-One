from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.common import EntitySchema


class CustomerCreate(BaseModel):
    user_id: UUID
    external_customer_id: str | None = Field(
        default=None,
        max_length=100,
    )
    phone: str | None = Field(
        default=None,
        max_length=32,
    )
    metadata_json: dict[str, Any] = Field(default_factory=dict)


class CustomerUpdate(BaseModel):
    external_customer_id: str | None = Field(
        default=None,
        max_length=100,
    )
    phone: str | None = Field(
        default=None,
        max_length=32,
    )
    risk_flag: bool | None = None
    metadata_json: dict[str, Any] | None = None


class CustomerRead(EntitySchema):
    user_id: UUID
    external_customer_id: str | None
    phone: str | None
    risk_flag: bool
    metadata_json: dict[str, Any]
