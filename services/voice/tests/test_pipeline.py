import asyncio

import pytest

from voice_service.domain import ActorContext, Consent, Language
from voice_service.mocks import (
    AlwaysInterrupted,
    DeterministicMockAI,
    DeterministicMockSTT,
    DeterministicMockTTS,
    MockCallingTransport,
    NeverInterrupted,
    SlowMockSTT,
)
from voice_service.pipeline import (
    TranscriptionConsentRequired,
    VoicePipeline,
    VoicePipelineCancelled,
    VoicePipelineInterrupted,
    VoicePipelineTimeout,
)
from voice_service.ports import AudioFrame
from voice_service.service import CallService


def pipeline(
    transport: MockCallingTransport,
    *,
    stt=DeterministicMockSTT(),
    interruption=NeverInterrupted(),
    timeout: float = 1.0,
) -> VoicePipeline:
    return VoicePipeline(
        stt=stt,
        ai=DeterministicMockAI(),
        tts=DeterministicMockTTS(),
        transport=transport,
        interruption=interruption,
        timeout_seconds=timeout,
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("language", [Language.ENGLISH, Language.BANGLA])
async def test_mock_stt_ai_tts_pipeline(
    service: CallService,
    actor_a: ActorContext,
    transport: MockCallingTransport,
    language: Language,
) -> None:
    session = service.create_session(
        actor=actor_a, language=language, consent=Consent(transcription=True)
    )
    result = await pipeline(transport).process_turn(session, AudioFrame(b"mock-audio"))
    assert result.language == language.value
    assert result.audio_byte_count > 0
    assert len(transport.audio_outputs) == 1


@pytest.mark.asyncio
async def test_pipeline_requires_transcription_consent(
    service: CallService, actor_a: ActorContext, transport: MockCallingTransport
) -> None:
    session = service.create_session(actor=actor_a, language=Language.ENGLISH)
    with pytest.raises(TranscriptionConsentRequired):
        await pipeline(transport).process_turn(session, AudioFrame(b"mock"))


@pytest.mark.asyncio
async def test_pipeline_cancellation(
    service: CallService, actor_a: ActorContext, transport: MockCallingTransport
) -> None:
    session = service.create_session(
        actor=actor_a, language=Language.ENGLISH, consent=Consent(transcription=True)
    )
    cancellation = asyncio.Event()
    cancellation.set()
    with pytest.raises(VoicePipelineCancelled):
        await pipeline(transport).process_turn(session, AudioFrame(b"mock"), cancellation)


@pytest.mark.asyncio
async def test_pipeline_interruption(
    service: CallService, actor_a: ActorContext, transport: MockCallingTransport
) -> None:
    session = service.create_session(
        actor=actor_a, language=Language.ENGLISH, consent=Consent(transcription=True)
    )
    with pytest.raises(VoicePipelineInterrupted):
        await pipeline(transport, interruption=AlwaysInterrupted()).process_turn(
            session, AudioFrame(b"mock")
        )


@pytest.mark.asyncio
async def test_pipeline_timeout(
    service: CallService, actor_a: ActorContext, transport: MockCallingTransport
) -> None:
    session = service.create_session(
        actor=actor_a, language=Language.ENGLISH, consent=Consent(transcription=True)
    )
    with pytest.raises(VoicePipelineTimeout):
        await pipeline(transport, stt=SlowMockSTT(), timeout=0.01).process_turn(
            session, AudioFrame(b"mock")
        )
