import io
import os
import wave
from pathlib import Path

import pytest

from voice_service.domain import Language
from voice_service.local_ai.config import LocalAIConfig
from voice_service.local_ai.stt import FasterWhisperSTT
from voice_service.local_ai.tts import PiperLocalTTS
from voice_service.ports import AudioFrame


def short_silence() -> bytes:
    output = io.BytesIO()
    with wave.open(output, "wb") as target:
        target.setnchannels(1)
        target.setsampwidth(2)
        target.setframerate(16_000)
        target.writeframes(b"\x00\x00" * 1_600)
    return output.getvalue()


@pytest.mark.asyncio
@pytest.mark.parametrize("language", [Language.ENGLISH, Language.BANGLA])
async def test_optional_local_stt_model(language: Language) -> None:
    value = os.environ.get(
        "LOCAL_WHISPER_EN_MODEL_PATH"
        if language is Language.ENGLISH
        else "LOCAL_WHISPER_BN_MODEL_PATH"
    ) or os.environ.get("LOCAL_WHISPER_MODEL_PATH")
    if not value or not Path(value).is_dir():
        pytest.skip("LOCAL_WHISPER_MODEL_PATH is not provisioned")
    path = Path(value)
    config = LocalAIConfig(stt_model_path=path, stt_allowed_paths=(path,), timeout_seconds=60)
    result = await FasterWhisperSTT(config).transcribe(
        AudioFrame(short_silence(), "audio/wav"), language
    )
    assert isinstance(result, str)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("language", "variable"),
    [(Language.ENGLISH, "PIPER_EN_MODEL_PATH"), (Language.BANGLA, "PIPER_BN_MODEL_PATH")],
)
async def test_optional_local_tts_model(language: Language, variable: str) -> None:
    value = os.environ.get(variable)
    if not value or not Path(value).is_file():
        pytest.skip(f"{variable} is not provisioned")
    config = LocalAIConfig(piper_models={language.value: Path(value)}, timeout_seconds=60)
    output = await PiperLocalTTS(config).synthesize(
        "Hello" if language is Language.ENGLISH else "হ্যালো", language
    )
    assert output.content_type == "audio/wav"
    assert output.data.startswith(b"RIFF")
