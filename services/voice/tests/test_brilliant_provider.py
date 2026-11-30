from dataclasses import replace

import pytest

from voice_service.providers.brilliant.adapter import BrilliantAdapter
from voice_service.providers.brilliant.config import BrilliantConfig, BrilliantFeatureUnavailable
from voice_service.providers.brilliant.contracts import AIMediaReadiness
from voice_service.providers.brilliant.models import (
    BrilliantCapabilities,
    BrilliantEventType,
    CapabilityStatus,
)
from voice_service.providers.brilliant.security import (
    ProviderAccountMapping,
    ProviderAccountRegistry,
    SimulatorEventAuthority,
    UntrustedProviderEvent,
    validate_event,
)
from voice_service.providers.brilliant.simulator import BrilliantSimulator


def test_provider_is_disabled_by_default() -> None:
    config = BrilliantConfig()
    assert config.enabled is False
    assert config.live_network_enabled is False


def test_live_network_cannot_be_enabled_without_verified_specification() -> None:
    with pytest.raises(ValueError, match="unavailable"):
        BrilliantConfig(enabled=True, live_network_enabled=True)


def test_documented_capability_reporting_is_conservative() -> None:
    capabilities = BrilliantCapabilities.documented_provider()
    assert capabilities.supports_call_history is CapabilityStatus.VERIFIED_SUPPORTED
    assert capabilities.supports_extension_directory is CapabilityStatus.VERIFIED_SUPPORTED
    assert capabilities.supports_sip_trunk is CapabilityStatus.VERIFIED_SUPPORTED
    assert capabilities.supports_webhook_delivery is CapabilityStatus.UNVERIFIED
    assert capabilities.supports_external_media_stream is CapabilityStatus.UNVERIFIED
    assert capabilities.supports_ai_call_control is CapabilityStatus.UNVERIFIED


def test_simulator_capabilities_do_not_imply_live_support() -> None:
    simulated = BrilliantCapabilities.simulator()
    assert simulated.supports_call_events is CapabilityStatus.SIMULATED_ONLY
    assert simulated.supports_programmatic_dial is CapabilityStatus.SIMULATED_ONLY
    assert simulated.supports_external_media_stream is CapabilityStatus.UNVERIFIED


def test_simulator_scenarios_are_deterministic() -> None:
    authority = SimulatorEventAuthority()
    first = BrilliantSimulator(authority).incoming_completed()
    second = BrilliantSimulator(authority).incoming_completed()
    assert first == second
    assert [event.event_type for event in first] == [
        BrilliantEventType.INCOMING,
        BrilliantEventType.RINGING,
        BrilliantEventType.ANSWERED,
        BrilliantEventType.COMPLETED,
    ]


@pytest.mark.parametrize(
    ("scenario", "terminal"),
    [
        ("missed", BrilliantEventType.MISSED),
        ("busy", BrilliantEventType.BUSY),
        ("rejected", BrilliantEventType.REJECTED),
        ("failed", BrilliantEventType.FAILED),
        ("transferred", BrilliantEventType.TRANSFERRED),
        ("outgoing_completed", BrilliantEventType.COMPLETED),
    ],
)
def test_simulator_covers_required_scenarios(scenario: str, terminal: BrilliantEventType) -> None:
    simulator = BrilliantSimulator(SimulatorEventAuthority())
    events = getattr(simulator, scenario)()
    assert events[-1].event_type is terminal
    assert all(event.extension in BrilliantSimulator.EXTENSIONS for event in events)


def test_duplicate_and_out_of_order_helpers() -> None:
    simulator = BrilliantSimulator(SimulatorEventAuthority())
    events = simulator.incoming_completed()
    assert BrilliantSimulator.duplicate(events)[-1] == events[-1]
    reordered = BrilliantSimulator.out_of_order(events)
    assert reordered[1].event_type is BrilliantEventType.ANSWERED
    assert reordered[2].event_type is BrilliantEventType.RINGING


def test_malformed_and_unknown_events_are_rejected() -> None:
    simulator = BrilliantSimulator(SimulatorEventAuthority())
    event = simulator.incoming_completed()[0]
    with pytest.raises(ValueError, match="call identifier"):
        validate_event(replace(event, provider_call_id="bad id with spaces"))
    with pytest.raises(ValueError, match="Unknown provider event"):
        validate_event(replace(event, event_type="not-real"))  # type: ignore[arg-type]


def test_simulator_proof_cannot_be_forged() -> None:
    authority = SimulatorEventAuthority()
    with pytest.raises(UntrustedProviderEvent):
        authority.verify(object())


def test_live_and_media_operations_fail_closed() -> None:
    authority = SimulatorEventAuthority()
    tenant = ProviderAccountMapping("sim-brilliant-account", __import__("uuid").uuid4())
    adapter = BrilliantAdapter(
        config=BrilliantConfig(),
        accounts=ProviderAccountRegistry([tenant]),
        authority=authority,
    )
    with pytest.raises(BrilliantFeatureUnavailable):
        adapter.require_live_feature("supports_programmatic_dial")
    with pytest.raises(BrilliantFeatureUnavailable):
        AIMediaReadiness().require_media_interface()
