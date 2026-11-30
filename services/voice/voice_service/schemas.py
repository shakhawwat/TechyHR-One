from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from types import MappingProxyType
from typing import Mapping
from uuid import UUID, uuid4

from voice_service.states import CallState


class CallEventType(StrEnum):
    SESSION_CREATED = "session.created"
    STATE_CHANGED = "session.state_changed"
    HANDOVER_REQUESTED = "handover.requested"
    PIPELINE_FAILED = "pipeline.failed"
    PROVIDER_CALLBACK = "provider.callback"


SAFE_METADATA_KEYS = frozenset({"reason_code", "transport", "target_queue", "language"})


def sanitized_metadata(values: Mapping[str, str] | None = None) -> Mapping[str, str]:
    values = values or {}
    unsafe = set(values) - SAFE_METADATA_KEYS
    if unsafe:
        raise ValueError(f"Unsafe event metadata keys: {', '.join(sorted(unsafe))}")
    return MappingProxyType({key: str(value)[:128] for key, value in values.items()})


@dataclass(frozen=True)
class CallEvent:
    tenant_id: UUID
    call_id: UUID
    event_type: CallEventType
    state: CallState
    actor_reference: str
    metadata: Mapping[str, str] = field(default_factory=sanitized_metadata)
    event_id: UUID = field(default_factory=uuid4)
    occurred_at: datetime = field(default_factory=lambda: datetime.now(UTC))
