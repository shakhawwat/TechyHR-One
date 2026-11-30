from uuid import UUID

from voice_service.domain import ActorKind, CallSession, Consent, Language
from voice_service.postgres import CallPersistenceOptions, PostgresVoiceRepository
from voice_service.providers.brilliant.config import BrilliantConfig, BrilliantFeatureUnavailable
from voice_service.providers.brilliant.mapping import state_for_event
from voice_service.providers.brilliant.models import (
    AdapterOutcome,
    AdapterResult,
    BrilliantCapabilities,
    BrilliantEventType,
    BrilliantProviderEvent,
)
from voice_service.providers.brilliant.security import (
    ProviderAccountRegistry,
    SimulatorEventAuthority,
    SpoofedTenantError,
    validate_event,
)
from voice_service.schemas import CallEventType
from voice_service.states import InvalidCallTransition


class UnknownBrilliantEvent(ValueError):
    pass


class BrilliantAdapter:
    def __init__(
        self,
        *,
        config: BrilliantConfig,
        accounts: ProviderAccountRegistry,
        authority: SimulatorEventAuthority,
    ) -> None:
        self.config = config
        self.accounts = accounts
        self.authority = authority

    @property
    def documented_capabilities(self) -> BrilliantCapabilities:
        return BrilliantCapabilities.documented_provider()

    def require_live_feature(self, capability_name: str) -> None:
        capability = getattr(self.documented_capabilities, capability_name, None)
        if not self.config.enabled or not self.config.live_network_enabled:
            raise BrilliantFeatureUnavailable("Live Brilliant integration is disabled")
        if capability is None or capability.value != "verified_supported":
            raise BrilliantFeatureUnavailable(f"Brilliant capability is not verified: {capability_name}")

    async def process_simulator_event(
        self,
        event: BrilliantProviderEvent,
        *,
        trusted_tenant_id: UUID,
        proof: object,
        repository: PostgresVoiceRepository,
    ) -> AdapterResult:
        self.authority.verify(proof)
        validate_event(event)
        mapped_tenant = self.accounts.resolve(event.account_id, trusted_tenant_id)
        if event.claimed_tenant_id is not None and event.claimed_tenant_id != mapped_tenant:
            raise SpoofedTenantError("Event tenant claim conflicts with server-owned mapping")

        existing = await repository.find_by_provider_call_id(
            self.config.provider_name, event.provider_call_id
        )
        is_creation = event.event_type in {
            BrilliantEventType.INCOMING,
            BrilliantEventType.OUTGOING_CREATED,
        }
        if existing is None:
            if not is_creation:
                raise UnknownBrilliantEvent("Provider call must be created before lifecycle events")
            direction = "inbound" if event.event_type is BrilliantEventType.INCOMING else "outbound"
            session = CallSession(
                tenant_id=mapped_tenant,
                owner_actor_id=f"brilliant-extension:{event.extension or 'unknown'}",
                owner_kind=ActorKind.EXTERNAL_CUSTOMER,
                language=Language.ENGLISH,
                consent=Consent(),
            )
            created = await repository.create(
                session,
                CallPersistenceOptions(
                    direction=direction,
                    channel="other",
                    provider=self.config.provider_name,
                    provider_call_id=event.provider_call_id,
                    caller_ref=f"extension:{event.extension}" if event.extension else None,
                ),
                source_event_id=event.event_id,
            )
            return AdapterResult(
                AdapterOutcome.APPLIED,
                created.session.call_id,
                created.session.state.value,
                created.version,
            )

        if await repository.has_source_event(existing.session.call_id, event.event_id):
            return AdapterResult(
                AdapterOutcome.DUPLICATE,
                existing.session.call_id,
                existing.session.state.value,
                existing.version,
            )
        if is_creation:
            raise UnknownBrilliantEvent("Provider call identifier already exists")
        target = state_for_event(event.event_type)
        if target is None:
            raise UnknownBrilliantEvent(f"Unsupported Brilliant event: {event.event_type.value}")
        event_type = (
            CallEventType.HANDOVER_REQUESTED
            if event.event_type is BrilliantEventType.TRANSFER_REQUESTED
            else CallEventType.PROVIDER_CALLBACK
        )
        metadata = {"transport": "brilliant-simulator", "reason_code": event.event_type.value}
        if event.event_type in {BrilliantEventType.TRANSFER_REQUESTED, BrilliantEventType.TRANSFERRED}:
            metadata["target_queue"] = event.target_extension or "unknown"
        try:
            transitioned = await repository.transition(
                existing.session.call_id,
                target,
                expected_version=existing.version,
                event_type=event_type,
                source_event_id=event.event_id,
                metadata=metadata,
            )
        except InvalidCallTransition:
            return AdapterResult(
                AdapterOutcome.OUT_OF_ORDER,
                existing.session.call_id,
                existing.session.state.value,
                existing.version,
            )
        outcome = (
            AdapterOutcome.DUPLICATE
            if transitioned.duplicate_source_event
            else AdapterOutcome.APPLIED
        )
        return AdapterResult(
            outcome,
            transitioned.call.session.call_id,
            transitioned.call.session.state.value,
            transitioned.call.version,
        )
