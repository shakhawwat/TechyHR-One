import asyncio
from dataclasses import dataclass, field

from voice_service.domain import CallSession, Language
from voice_service.ports import AudioFrame


@dataclass
class MockCallingTransport:
    actions: list[tuple[str, str]] = field(default_factory=list)
    audio_outputs: list[AudioFrame] = field(default_factory=list)

    async def ring(self, session: CallSession) -> None:
        self.actions.append(("ring", str(session.call_id)))

    async def accept(self, session: CallSession) -> None:
        self.actions.append(("accept", str(session.call_id)))

    async def end(self, session: CallSession) -> None:
        self.actions.append(("end", str(session.call_id)))

    async def send_audio(self, session: CallSession, audio: AudioFrame) -> None:
        self.audio_outputs.append(audio)


class DeterministicMockSTT:
    async def transcribe(self, audio: AudioFrame, language: Language) -> str:
        return f"mock-input:{language.value}:{len(audio.data)}"


class DeterministicMockAI:
    async def respond(self, text: str, language: Language) -> str:
        prefix = "mock-response" if language is Language.ENGLISH else "মক-উত্তর"
        return f"{prefix}:{text}"


class DeterministicMockTTS:
    async def synthesize(self, text: str, language: Language) -> AudioFrame:
        return AudioFrame(f"{language.value}:{text}".encode())


@dataclass
class MockHumanHandover:
    requests: list[tuple[str, str]] = field(default_factory=list)

    async def request(self, session: CallSession, target_queue: str) -> str:
        self.requests.append((str(session.call_id), target_queue))
        return f"mock-transfer:{session.call_id}"


class NeverInterrupted:
    def interrupted(self) -> bool:
        return False


class AlwaysInterrupted:
    def interrupted(self) -> bool:
        return True


class SlowMockSTT:
    async def transcribe(self, audio: AudioFrame, language: Language) -> str:
        await asyncio.sleep(60)
        return "unreachable"
