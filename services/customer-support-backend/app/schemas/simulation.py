from datetime import datetime
from typing import Any, Dict, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class SimulationCreate(BaseModel):
    name: str = "Deterministic Pilot Run"
    seed: int = 2026
    configuration: Optional[Dict[str, Any]] = None


class SimulationRead(BaseModel):
    id: UUID
    name: str
    seed: int
    status: str
    scenario_count: int
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    configuration: Dict[str, Any]
    summary: Dict[str, Any]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class SimulationReadinessRead(BaseModel):
    ready: bool
    completed_runs: int
    successful_runs: int
    latest_success_at: Optional[datetime] = None
    reason: Optional[str] = None
