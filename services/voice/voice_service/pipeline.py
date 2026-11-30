import asyncio
from dataclasses import dataclass

from voice_service.domain import CallSession
from voice_service.ports import (
    AIResponseEngine,
    AudioFrame,
    CallingTransport,
    InterruptionController,
    SpeechToText,
    TextToSpeech,
)


class VoicePipelineError(RuntimeError):
    pass


class VoicePipelineTimeout(VoicePipelineError):
    pass


class VoicePipelineCancelled(VoicePipelineError):
    pass


class VoicePipelineInterrupted(VoicePipelineError):
    pass


class TranscriptionConsentRequired(VoicePipelineError):
    pass


@dataclass(frozen=True)
class VoiceTurnResult:
    language: str
    input_character_count: int
    response_character_count: int
    audio_byte_count: int


class VoicePipeline:
    def __init__(
        self,
        *,
        stt: SpeechToText,
        ai: AIResponseEngine,
        tts: TextToSpeech,
        transport: CallingTransport,
        interruption: InterruptionController,
        timeout_seconds: float,
    ) -> None:
        self._stt = stt
        self._ai = ai
        self._tts = tts
        self._transport = transport
        self._interruption = interruption
        self._timeout = timeout_seconds

    async def process_turn(
        self,
        session: CallSession,
        audio: AudioFrame,
        cancellation: asyncio.Event | None = None,
    ) -> VoiceTurnResult:
        if not session.consent.transcription:
            raise TranscriptionConsentRequired("Explicit transcription consent is required")

        async def execute() -> VoiceTurnResult:
            if cancellation and cancellation.is_set():
                raise VoicePipelineCancelled("Voice turn cancelled")
            text = await self._stt.transcribe(audio, session.language)
            if self._interruption.interrupted():
                raise VoicePipelineInterrupted("Caller interrupted the voice turn")
            if cancellation and cancellation.is_set():
                raise VoicePipelineCancelled("Voice turn cancelled")
            response = await self._ai.respond(text, session.language)
            output = await self._tts.synthesize(response, session.language)
            if self._interruption.interrupted():
                raise VoicePipelineInterrupted("Caller interrupted audio output")
            if cancellation and cancellation.is_set():
                raise VoicePipelineCancelled("Voice turn cancelled")
            await self._transport.send_audio(session, output)
            return VoiceTurnResult(
                language=session.language.value,
                input_character_count=len(text),
                response_character_count=len(response),
                audio_byte_count=len(output.data),
            )

        try:
            return await asyncio.wait_for(execute(), timeout=self._timeout)
        except TimeoutError as exc:
            raise VoicePipelineTimeout("Voice turn timed out") from exc
