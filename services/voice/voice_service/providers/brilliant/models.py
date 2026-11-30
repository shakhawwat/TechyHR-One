from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID


class CapabilityStatus(StrEnum):
    VERIFIED_SUPPORTED = "verified_supported"
    VERIFIED_UNSUPPORTED = "verified_unsupported"
    UNVERIFIED = "unverified"
    SIMULATED_ONLY = "simulated_only"


@dataclass(frozen=True)
class BrilliantCapabilities:
    supports_call_events: CapabilityStatus
    supports_call_history: CapabilityStatus
    supports_extension_directory: CapabilityStatus
    supports_programmatic_dial: CapabilityStatus
    supports_programmatic_answer: CapabilityStatus
    supports_call_transfer: CapabilityStatus
    supports_webhook_delivery: CapabilityStatus
    supports_sip_trunk: CapabilityStatus
    supports_external_media_stream: CapabilityStatus
    supports_ai_call_control: CapabilityStatus

    @classmethod
    def documented_provider(cls) -> "BrilliantCapabilities":
        return cls(
            supports_call_events=CapabilityStatus.UNVERIFIED,
            supports_call_history=CapabilityStatus.VERIFIED_SUPPORTED,
            supports_extension_directory=CapabilityStatus.VERIFIED_SUPPORTED,
            supports_programmatic_dial=CapabilityStatus.UNVERIFIED,
            supports_programmatic_answer=CapabilityStatus.UNVERIFIED,
            supports_call_transfer=CapabilityStatus.UNVERIFIED,
            supports_webhook_delivery=CapabilityStatus.UNVERIFIED,
            supports_sip_trunk=CapabilityStatus.VERIFIED_SUPPORTED,
            supports_external_media_stream=CapabilityStatus.UNVERIFIED,
            supports_ai_call_control=CapabilityStatus.UNVERIFIED,
        )

    @classmethod
    def simulator(cls) -> "BrilliantCapabilities":
        return cls(
            supports_call_events=CapabilityStatus.SIMULATED_ONLY,
            supports_call_history=CapabilityStatus.SIMULATED_ONLY,
            supports_extension_directory=CapabilityStatus.SIMULATED_ONLY,
            supports_programmatic_dial=CapabilityStatus.SIMULATED_ONLY,
            supports_programmatic_answer=CapabilityStatus.SIMULATED_ONLY,
            supports_call_transfer=CapabilityStatus.SIMULATED_ONLY,
            supports_webhook_delivery=CapabilityStatus.SIMULATED_ONLY,
            supports_sip_trunk=CapabilityStatus.UNVERIFIED,
            supports_external_media_stream=CapabilityStatus.UNVERIFIED,
            supports_ai_call_control=CapabilityStatus.UNVERIFIED,
        )


class BrilliantEventType(StrEnum):
    INCOMING = "incoming"
    OUTGOING_CREATED = "outgoing_created"
    RINGING = "ringing"
    ANSWERED = "answered"
    COMPLETED = "completed"
    MISSED = "missed"
    BUSY = "busy"
    REJECTED = "rejected"
    FAILED = "failed"
    TRANSFER_REQUESTED = "transfer_requested"
    TRANSFERRED = "transferred"


@dataclass(frozen=True)
class BrilliantProviderEvent:
    account_id: str
    event_id: str
    provider_call_id: str
    event_type: BrilliantEventType
    occurred_at: datetime
    extension: str | None = None
    target_extension: str | None = None
    claimed_tenant_id: UUID | None = None


class AdapterOutcome(StrEnum):
    APPLIED = "applied"
    DUPLICATE = "duplicate"
    OUT_OF_ORDER = "out_of_order"


@dataclass(frozen=True)
class AdapterResult:
    outcome: AdapterOutcome
    call_id: UUID
    status: str
    version: int
