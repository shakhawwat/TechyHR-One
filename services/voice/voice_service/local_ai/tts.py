import asyncio
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from voice_service.domain import Language
from voice_service.local_ai.audio import validate_wave_bytes
from voice_service.local_ai.config import LocalAIConfig
from voice_service.local_ai.errors import (
    LocalInferenceTimeout,
    LocalModelUnavailable,
    LocalSynthesisError,
    UnsupportedVoiceLanguage,
)
from voice_service.ports import AudioFrame


class PiperLocalTTS:
    """Offline Piper CLI adapter requiring an explicit installed voice model."""

    def __init__(self, config: LocalAIConfig) -> None:
        self.config = config

    async def synthesize(self, text: str, language: Language) -> AudioFrame:
        model = self.config.piper_models.get(language.value)
        if model is None:
            raise UnsupportedVoiceLanguage(
                f"No allowlisted local Piper model configured for {language.value}"
            )
        model = Path(model)
        if not model.is_file():
            raise LocalModelUnavailable(f"Local Piper model is missing: {model}")
        environment_executable = shutil.which("piper")
        sibling_executable = Path(sys.executable).with_name("piper")
        executable = environment_executable or (
            str(sibling_executable) if sibling_executable.is_file() else None
        )
        if executable is None:
            raise LocalModelUnavailable("Piper executable is not installed")
        bounded_text = " ".join(text.split())[: self.config.max_output_characters]

        def run() -> bytes:
            with tempfile.NamedTemporaryFile(suffix=".wav") as output:
                try:
                    subprocess.run(
                        [executable, "--model", str(model), "--output_file", output.name],
                        input=bounded_text.encode(),
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.PIPE,
                        check=True,
                        timeout=self.config.timeout_seconds,
                    )
                except subprocess.TimeoutExpired as exc:
                    raise LocalInferenceTimeout("Local TTS timed out") from exc
                except subprocess.CalledProcessError as exc:
                    raise LocalSynthesisError("Local TTS generation failed") from exc
                output.seek(0)
                data = output.read(self.config.max_audio_bytes + 1)
            if not data or len(data) > self.config.max_audio_bytes:
                raise LocalSynthesisError("Generated TTS audio is empty or oversized")
            return data

        data = await asyncio.to_thread(run)
        validate_wave_bytes(
            data,
            max_bytes=self.config.max_audio_bytes,
            max_seconds=self.config.max_audio_seconds,
        )
        return AudioFrame(data, "audio/wav")
