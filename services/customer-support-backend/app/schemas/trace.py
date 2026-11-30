from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class TraceEventRead(BaseModel):
    event_id: UUID | str
    event_type: str
    source_type: str
    source_id: UUID | str
    timestamp: datetime
    sequence: int
    status: str | None = None
    title: str
    summary: str
    duration_ms: int | None = None
    reason_codes: list[str] = Field(default_factory=list)
    confidence: float | None = None
    input_references: list[dict[str, Any]] = Field(default_factory=list)
    output_json: dict[str, Any] = Field(default_factory=dict)
    error_code: str | None = None
    error_message: str | None = None
    metadata_json: dict[str, Any] = Field(default_factory=dict)


class AgentRunTraceRead(BaseModel):
    agent_run_id: UUID
    ticket_id: UUID
    status: str
    intent: str | None
    risk_level: str | None
    requires_approval: bool
    started_at: datetime | None
    completed_at: datetime | None
    total_duration_ms: int | None
    steps: list[TraceEventRead]
    decisions: dict[str, Any] = Field(default_factory=dict)
    approval: dict[str, Any] | None = None
    assignment: dict[str, Any] | None = None
    lifecycle: dict[str, Any] | None = None
    notifications: list[dict[str, Any]] = Field(default_factory=list)
    memory_context: dict[str, Any] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)


class TicketTimelineRead(BaseModel):
    ticket_id: UUID
    events: list[TraceEventRead]
    limit: int
    offset: int
    total: int


class TraceStepDetailRead(BaseModel):
    step: TraceEventRead
    input_json: dict[str, Any] = Field(default_factory=dict)
    output_json: dict[str, Any] = Field(default_factory=dict)
