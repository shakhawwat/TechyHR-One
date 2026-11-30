from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from enum import StrEnum
from uuid import UUID, uuid4

from voice_service.states import CallState, require_transition


class Language(StrEnum):
    ENGLISH = "en"
    BANGLA = "bn"


class ActorKind(StrEnum):
    EMPLOYEE = "employee"
    HUMAN_AGENT = "human_agent"
    EXTERNAL_CUSTOMER = "external_customer"
    PUBLIC_CALLER = "public_caller"


@dataclass(frozen=True)
class ActorContext:
    tenant_id: UUID
    actor_id: str
    kind: ActorKind
    identity_verified: bool


@dataclass(frozen=True)
class Consent:
    recording: bool = False
    transcription: bool = False


@dataclass(frozen=True)
class CallSession:
    tenant_id: UUID
    owner_actor_id: str
    owner_kind: ActorKind
    language: Language
    consent: Consent
    call_id: UUID = field(default_factory=uuid4)
    state: CallState = CallState.CREATED
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def transition(self, target: CallState) -> "CallSession":
        require_transition(self.state, target)
        return replace(self, state=target, updated_at=datetime.now(UTC))
