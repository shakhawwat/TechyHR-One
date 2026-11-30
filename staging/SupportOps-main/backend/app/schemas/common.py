from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class ORMModel(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        use_enum_values=True,
    )


class TimestampSchema(ORMModel):
    created_at: datetime
    updated_at: datetime


class EntitySchema(TimestampSchema):
    id: UUID


class MessageResponse(BaseModel):
    message: str
