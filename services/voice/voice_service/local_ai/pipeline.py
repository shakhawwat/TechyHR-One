import asyncio
from dataclasses import dataclass
from time import perf_counter

from voice_service.domain import CallSession
from voice_service.local_ai.errors import LocalInferenceCancelled, LocalInferenceTimeout
from voice_service.local_ai.response import ResponseDecision
from voice_service.pipeline import TranscriptionConsentRequired
from voice_service.ports import AIResponseEngine, AudioFrame, SpeechToText, TextToSpeech


@dataclass(frozen=True)
class LocalVoiceResult:
    transcript: str
    response: str
    output_audio: AudioFrame
    request_handover: bool
    stt_seconds: float
    response_seconds: float
    tts_seconds: float
    total_seconds: float
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None


class LocalVoicePipeline:
    def __init__(
        self,
        *,
        stt: SpeechToText,
        ai: AIResponseEngine,
        tts: TextToSpeech,
        timeout_seconds: float,
    ) -> None:
        self.stt = stt
        self.ai = ai
        self.tts = tts
        self.timeout_seconds = timeout_seconds

    async def process(
        self,
        session: CallSession,
        audio: AudioFrame,
        cancellation: asyncio.Event | None = None,
    ) -> LocalVoiceResult:
        if not session.consent.transcription:
            raise TranscriptionConsentRequired("Explicit development transcription consent required")

        async def execute() -> LocalVoiceResult:
            total_start = perf_counter()
            self._cancelled(cancellation)
            started = perf_counter()
            transcript = await self.stt.transcribe(audio, session.language)
            stt_seconds = perf_counter() - started
            self._cancelled(cancellation)
            started = perf_counter()
            decide = getattr(self.ai, "decide", None)
            if decide:
                decision = await decide(transcript, session.language)
            else:
                decision = ResponseDecision(await self.ai.respond(transcript, session.language))
            response_seconds = perf_counter() - started
            self._cancelled(cancellation)
            started = perf_counter()
            output = await self.tts.synthesize(decision.text, session.language)
            tts_seconds = perf_counter() - started
            self._cancelled(cancellation)
            return LocalVoiceResult(
                transcript=transcript,
                response=decision.text,
                output_audio=output,
                request_handover=decision.request_handover,
                stt_seconds=stt_seconds,
                response_seconds=response_seconds,
                tts_seconds=tts_seconds,
                total_seconds=perf_counter() - total_start,
                prompt_tokens=decision.prompt_tokens,
                completion_tokens=decision.completion_tokens,
                total_tokens=decision.total_tokens,
            )

        try:
            return await asyncio.wait_for(execute(), self.timeout_seconds)
        except TimeoutError as exc:
            raise LocalInferenceTimeout("Local voice pipeline timed out") from exc

    @staticmethod
    def _cancelled(cancellation: asyncio.Event | None) -> None:
        if cancellation and cancellation.is_set():
            raise LocalInferenceCancelled("Local voice processing cancelled")
