from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from voice_service.domain import CallSession, Language


@dataclass(frozen=True)
class AudioFrame:
    data: bytes
    content_type: str = "audio/mock"


class CallingTransport(Protocol):
    """Provider-neutral transport implemented later by WebRTC, LiveKit, or SIP."""

    async def ring(self, session: CallSession) -> None: ...
    async def accept(self, session: CallSession) -> None: ...
    async def end(self, session: CallSession) -> None: ...
    async def send_audio(self, session: CallSession, audio: AudioFrame) -> None: ...


class WebRTCTransport(CallingTransport, Protocol):
    """Future authenticated browser/app calling adapter."""


class LiveKitTransport(CallingTransport, Protocol):
    """Future tenant-bound LiveKit room/token adapter."""


class SipPstnTransport(CallingTransport, Protocol):
    """Future regulated SIP/PSTN carrier adapter."""


class SpeechToText(Protocol):
    async def transcribe(self, audio: AudioFrame, language: Language) -> str: ...


class AIResponseEngine(Protocol):
    async def respond(self, text: str, language: Language) -> str: ...


class TextToSpeech(Protocol):
    async def synthesize(self, text: str, language: Language) -> AudioFrame: ...


class HumanHandover(Protocol):
    async def request(self, session: CallSession, target_queue: str) -> str: ...


class InterruptionController(Protocol):
    def interrupted(self) -> bool: ...


class CallEventSink(Protocol):
    def append(self, event: object) -> None: ...


class CallRepository(Protocol):
    def add(self, session: CallSession) -> None: ...
    def get(self, call_id: UUID) -> CallSession | None: ...
    def save(self, session: CallSession) -> None: ...
