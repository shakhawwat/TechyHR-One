import pytest

from voice_service.domain import ActorContext, Consent, Language
from voice_service.mocks import MockHumanHandover
from voice_service.schemas import CallEventType
from voice_service.service import (
    AuthenticationRequiredError,
    CallAccessDeniedError,
    CallService,
    InMemoryCallEventSink,
)
from voice_service.states import CallState, InvalidCallTransition


def test_session_creation_is_tenant_owned_and_records_event(
    service: CallService, actor_a: ActorContext, events: InMemoryCallEventSink
) -> None:
    session = service.create_session(actor=actor_a, language=Language.ENGLISH)
    assert session.tenant_id == actor_a.tenant_id
    assert session.state is CallState.CREATED
    assert events.events[0].event_type is CallEventType.SESSION_CREATED
    assert "transcript" not in events.events[0].metadata


@pytest.mark.asyncio
async def test_valid_call_lifecycle(service: CallService, actor_a: ActorContext) -> None:
    created = service.create_session(actor=actor_a, language=Language.ENGLISH)
    ringing = await service.ring_session(created.call_id, actor_a)
    active = await service.accept_session(created.call_id, actor_a)
    completed = await service.end_session(created.call_id, actor_a)
    assert [ringing.state, active.state, completed.state] == [
        CallState.RINGING,
        CallState.ACTIVE,
        CallState.COMPLETED,
    ]


@pytest.mark.asyncio
async def test_invalid_transition_is_rejected(service: CallService, actor_a: ActorContext) -> None:
    session = service.create_session(actor=actor_a, language=Language.ENGLISH)
    with pytest.raises(InvalidCallTransition):
        await service.accept_session(session.call_id, actor_a)


def test_session_cancellation(service: CallService, actor_a: ActorContext) -> None:
    session = service.create_session(actor=actor_a, language=Language.ENGLISH)
    assert service.cancel_session(session.call_id, actor_a).state is CallState.CANCELLED


@pytest.mark.asyncio
async def test_call_failure(service: CallService, actor_a: ActorContext) -> None:
    session = service.create_session(actor=actor_a, language=Language.ENGLISH)
    await service.ring_session(session.call_id, actor_a)
    failed = service.fail_session(session.call_id, actor_a, "mock_transport_error")
    assert failed.state is CallState.FAILED


@pytest.mark.asyncio
async def test_human_handover(
    service: CallService, actor_a: ActorContext, handover: MockHumanHandover
) -> None:
    session = service.create_session(actor=actor_a, language=Language.BANGLA)
    await service.ring_session(session.call_id, actor_a)
    await service.accept_session(session.call_id, actor_a)
    transferred = await service.request_handover(session.call_id, actor_a, "bn-support")
    assert transferred.state is CallState.TRANSFERRED
    assert handover.requests == [(str(session.call_id), "bn-support")]


def test_cross_tenant_status_is_denied(
    service: CallService, actor_a: ActorContext, actor_b: ActorContext
) -> None:
    session = service.create_session(actor=actor_a, language=Language.ENGLISH)
    with pytest.raises(CallAccessDeniedError):
        service.get_status(session.call_id, actor_b)


def test_missing_or_unverified_authentication_is_denied(
    service: CallService, actor_a: ActorContext
) -> None:
    with pytest.raises(AuthenticationRequiredError):
        service.create_session(actor=None, language=Language.ENGLISH)
    unverified = ActorContext(actor_a.tenant_id, "public-caller", actor_a.kind, False)
    with pytest.raises(AuthenticationRequiredError):
        service.create_session(actor=unverified, language=Language.ENGLISH)


def test_consent_defaults_to_disabled(service: CallService, actor_a: ActorContext) -> None:
    session = service.create_session(actor=actor_a, language=Language.ENGLISH)
    assert session.consent == Consent(recording=False, transcription=False)


@pytest.mark.parametrize("language", [Language.ENGLISH, Language.BANGLA])
def test_supported_languages(
    service: CallService, actor_a: ActorContext, language: Language
) -> None:
    assert service.create_session(actor=actor_a, language=language).language is language
