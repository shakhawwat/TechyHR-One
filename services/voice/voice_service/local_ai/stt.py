import asyncio
import tempfile
from pathlib import Path

from voice_service.domain import Language
from voice_service.local_ai.audio import validate_wave_bytes
from voice_service.local_ai.config import LocalAIConfig
from voice_service.local_ai.errors import (
    LocalInferenceTimeout,
    LocalModelUnavailable,
    UnsupportedVoiceLanguage,
)
from voice_service.ports import AudioFrame


class FasterWhisperSTT:
    """Lazy, local-files-only faster-whisper adapter; never downloads a model."""

    def __init__(self, config: LocalAIConfig) -> None:
        self.config = config
        self._model = None

    def _load(self):
        model_path = self.config.stt_model_path.resolve()
        allowed = {path.resolve() for path in self.config.stt_allowed_paths}
        if model_path not in allowed:
            raise LocalModelUnavailable("STT model path is not allowlisted")
        if not model_path.is_dir():
            raise LocalModelUnavailable(
                f"Local faster-whisper model is missing: {self.config.stt_model_path}"
            )
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise LocalModelUnavailable("faster-whisper is not installed") from exc
        if self._model is None:
            self._model = WhisperModel(
                str(model_path),
                device="cpu",
                compute_type="int8",
                cpu_threads=self.config.cpu_threads,
                local_files_only=True,
            )
        return self._model

    async def transcribe(self, audio: AudioFrame, language: Language) -> str:
        if language not in {Language.ENGLISH, Language.BANGLA}:
            raise UnsupportedVoiceLanguage(str(language))
        validate_wave_bytes(
            audio.data,
            max_bytes=self.config.max_audio_bytes,
            max_seconds=self.config.max_audio_seconds,
        )

        def run() -> str:
            model = self._load()
            with tempfile.NamedTemporaryFile(suffix=".wav") as temporary:
                temporary.write(audio.data)
                temporary.flush()
                segments, _ = model.transcribe(
                    temporary.name,
                    language=language.value,
                    beam_size=1,
                    vad_filter=True,
                )
                return " ".join(segment.text.strip() for segment in segments).strip()

        try:
            return await asyncio.wait_for(asyncio.to_thread(run), self.config.timeout_seconds)
        except TimeoutError as exc:
            raise LocalInferenceTimeout("Local STT timed out") from exc
