from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.common import EntitySchema


class ShipmentEventCreate(BaseModel):
    tracking_number: str = Field(
        min_length=3,
        max_length=100,
    )
    carrier: str = Field(
        min_length=1,
        max_length=100,
    )
    event_code: str | None = Field(
        default=None,
        max_length=100,
    )
    event_status: str = Field(
        min_length=1,
        max_length=100,
    )
    event_description: str | None = Field(
        default=None,
        max_length=2000,
    )
    event_location: str | None = Field(
        default=None,
        max_length=255,
    )
    occurred_at: datetime
    source: str = Field(
        default="manual",
        min_length=1,
        max_length=100,
    )
    retrieved_at: datetime | None = None


class ShipmentEventRead(EntitySchema):
    order_id: UUID
    tracking_number: str
    carrier: str
    event_code: str | None
    event_status: str
    event_description: str | None
    event_location: str | None
    occurred_at: datetime
    source: str
    retrieved_at: datetime | None
