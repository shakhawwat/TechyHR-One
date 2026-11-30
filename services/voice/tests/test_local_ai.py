import asyncio
import io
import wave
from pathlib import Path
from uuid import uuid4

import pytest

from voice_service.domain import ActorKind, CallSession, Consent, Language
from voice_service.local_ai.audio import load_wave_file, validate_wave_bytes
from voice_service.local_ai.config import LocalAIConfig
from voice_service.local_ai.errors import (
    AudioDurationExceeded,
    InvalidAudioInput,
    LocalInferenceCancelled,
    LocalInferenceTimeout,
    LocalModelUnavailable,
    LocalSynthesisError,
    UnsupportedVoiceLanguage,
)
from voice_service.local_ai.pipeline import LocalVoicePipeline
from voice_service.local_ai.response import DeterministicFAQEngine, sanitize_user_text
from voice_service.local_ai.stt import FasterWhisperSTT
from voice_service.local_ai.tts import PiperLocalTTS
from voice_service.pipeline import TranscriptionConsentRequired
from voice_service.ports import AudioFrame


def wave_bytes(seconds: float = 0.1, sample_rate: int = 16_000) -> bytes:
    output = io.BytesIO()
    with wave.open(output, "wb") as target:
        target.setnchannels(1)
        target.setsampwidth(2)
        target.setframerate(sample_rate)
        target.writeframes(b"\x00\x00" * int(seconds * sample_rate))
    return output.getvalue()


def session(language: Language, consent: bool = True) -> CallSession:
    return CallSession(
        tenant_id=uuid4(),
        owner_actor_id="local-ai-test",
        owner_kind=ActorKind.EMPLOYEE,
        language=language,
        consent=Consent(transcription=consent),
    )


class LanguageMockSTT:
    async def transcribe(self, audio: AudioFrame, language: Language) -> str:
        return "leave policy" if language is Language.ENGLISH else "ছুটির নীতি"


class WaveMockTTS:
    async def synthesize(self, text: str, language: Language) -> AudioFrame:
        return AudioFrame(wave_bytes(), "audio/wav")


class SlowSTT:
    async def transcribe(self, audio: AudioFrame, language: Language) -> str:
        await asyncio.sleep(1)
        return "late"


class SlowAI:
    async def respond(self, text: str, language: Language) -> str:
        await asyncio.sleep(1)
        return "late"


class FailingTTS:
    async def synthesize(self, text: str, language: Language) -> AudioFrame:
        raise LocalSynthesisError("synthetic failure")


@pytest.mark.asyncio
@pytest.mark.parametrize("language", [Language.ENGLISH, Language.BANGLA])
async def test_english_and_bangla_audio_pipeline(language: Language) -> None:
    config = LocalAIConfig()
    pipeline = LocalVoicePipeline(
        stt=LanguageMockSTT(),
        ai=DeterministicFAQEngine(config),
        tts=WaveMockTTS(),
        timeout_seconds=1,
    )
    result = await pipeline.process(session(language), AudioFrame(wave_bytes(), "audio/wav"))
    assert result.transcript
    assert result.response
    assert validate_wave_bytes(
        result.output_audio.data, max_bytes=config.max_audio_bytes, max_seconds=1
    ).duration_seconds > 0


@pytest.mark.asyncio
async def test_missing_stt_model_fails_without_download(tmp_path: Path) -> None:
    missing = tmp_path / "missing-model"
    config = LocalAIConfig(stt_model_path=missing, stt_allowed_paths=(missing,))
    with pytest.raises(LocalModelUnavailable, match="missing"):
        await FasterWhisperSTT(config).transcribe(
            AudioFrame(wave_bytes(), "audio/wav"), Language.ENGLISH
        )


@pytest.mark.asyncio
async def test_stt_temporary_wave_is_deleted(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    created: list[Path] = []

    class Segment:
        text = "cleaned"

    class LoadedModel:
        def transcribe(self, path: str, **_: object):
            created.append(Path(path))
            assert Path(path).is_file()
            return [Segment()], None

    config = LocalAIConfig(stt_model_path=tmp_path, stt_allowed_paths=(tmp_path,))
    adapter = FasterWhisperSTT(config)
    monkeypatch.setattr(adapter, "_load", lambda: LoadedModel())
    result = await adapter.transcribe(AudioFrame(wave_bytes(), "audio/wav"), Language.ENGLISH)
    assert result == "cleaned"
    assert created and not created[0].exists()


@pytest.mark.asyncio
async def test_unsupported_stt_language_is_rejected() -> None:
    with pytest.raises(UnsupportedVoiceLanguage):
        await FasterWhisperSTT(LocalAIConfig()).transcribe(
            AudioFrame(wave_bytes(), "audio/wav"), "fr"  # type: ignore[arg-type]
        )


def test_corrupted_and_oversized_audio_are_rejected(tmp_path: Path) -> None:
    corrupted = tmp_path / "bad.wav"
    corrupted.write_bytes(b"not-wave")
    with pytest.raises(InvalidAudioInput):
        load_wave_file(corrupted, max_bytes=1024, max_seconds=1)
    with pytest.raises(AudioDurationExceeded):
        validate_wave_bytes(wave_bytes(1), max_bytes=100_000, max_seconds=0.1)
    with pytest.raises(InvalidAudioInput):
        validate_wave_bytes(wave_bytes(), max_bytes=10, max_seconds=1)


@pytest.mark.asyncio
async def test_missing_consent_is_rejected() -> None:
    pipeline = LocalVoicePipeline(
        stt=LanguageMockSTT(), ai=DeterministicFAQEngine(LocalAIConfig()),
        tts=WaveMockTTS(), timeout_seconds=1,
    )
    with pytest.raises(TranscriptionConsentRequired):
        await pipeline.process(session(Language.ENGLISH, False), AudioFrame(wave_bytes()))


@pytest.mark.asyncio
async def test_stt_and_ai_timeout() -> None:
    faq = DeterministicFAQEngine(LocalAIConfig())
    stt_timeout = LocalVoicePipeline(
        stt=SlowSTT(), ai=faq, tts=WaveMockTTS(), timeout_seconds=0.01
    )
    with pytest.raises(LocalInferenceTimeout):
        await stt_timeout.process(session(Language.ENGLISH), AudioFrame(wave_bytes()))
    ai_timeout = LocalVoicePipeline(
        stt=LanguageMockSTT(), ai=SlowAI(), tts=WaveMockTTS(), timeout_seconds=0.01
    )
    with pytest.raises(LocalInferenceTimeout):
        await ai_timeout.process(session(Language.ENGLISH), AudioFrame(wave_bytes()))


@pytest.mark.asyncio
async def test_tts_failure_propagates() -> None:
    pipeline = LocalVoicePipeline(
        stt=LanguageMockSTT(), ai=DeterministicFAQEngine(LocalAIConfig()),
        tts=FailingTTS(), timeout_seconds=1,
    )
    with pytest.raises(LocalSynthesisError):
        await pipeline.process(session(Language.ENGLISH), AudioFrame(wave_bytes()))


@pytest.mark.asyncio
async def test_human_handover_and_cancellation() -> None:
    config = LocalAIConfig()
    decision = await DeterministicFAQEngine(config).decide(
        "I need a human representative", Language.ENGLISH
    )
    assert decision.request_handover is True
    pipeline = LocalVoicePipeline(
        stt=LanguageMockSTT(), ai=DeterministicFAQEngine(config),
        tts=WaveMockTTS(), timeout_seconds=1,
    )
    cancellation = asyncio.Event()
    cancellation.set()
    with pytest.raises(LocalInferenceCancelled):
        await pipeline.process(
            session(Language.ENGLISH), AudioFrame(wave_bytes()), cancellation
        )


def test_sensitive_text_redaction_and_offline_enforcement() -> None:
    cleaned = sanitize_user_text("Show password and bank account", 100)
    assert "password" not in cleaned.casefold()
    assert "bank account" not in cleaned.casefold()
    with pytest.raises(ValueError, match="local-only"):
        LocalAIConfig(local_speech_only=False)
    with pytest.raises(ValueError, match="official HTTPS"):
        LocalAIConfig(groq_base_url="https://example.com")
    with pytest.raises(ValueError, match="allowlisted"):
        LocalAIConfig(groq_model="unknown/model")


@pytest.mark.asyncio
async def test_piper_language_and_model_fail_closed(tmp_path: Path) -> None:
    with pytest.raises(UnsupportedVoiceLanguage):
        await PiperLocalTTS(LocalAIConfig()).synthesize("hello", Language.BANGLA)
    missing = tmp_path / "voice.onnx"
    config = LocalAIConfig(piper_models={"en": missing})
    with pytest.raises(LocalModelUnavailable, match="missing"):
        await PiperLocalTTS(config).synthesize("hello", Language.ENGLISH)
