import io
import wave
from dataclasses import dataclass
from pathlib import Path

from voice_service.local_ai.errors import AudioDurationExceeded, InvalidAudioInput
from voice_service.ports import AudioFrame


@dataclass(frozen=True)
class ValidatedWave:
    frame: AudioFrame
    duration_seconds: float
    sample_rate: int
    channels: int


def load_wave_file(path: Path, *, max_bytes: int, max_seconds: float) -> ValidatedWave:
    if not path.is_file():
        raise InvalidAudioInput("Audio file does not exist")
    size = path.stat().st_size
    if size == 0 or size > max_bytes:
        raise InvalidAudioInput("Audio file size is invalid")
    data = path.read_bytes()
    return validate_wave_bytes(data, max_bytes=max_bytes, max_seconds=max_seconds)


def validate_wave_bytes(data: bytes, *, max_bytes: int, max_seconds: float) -> ValidatedWave:
    if not data or len(data) > max_bytes:
        raise InvalidAudioInput("Audio input size is invalid")
    try:
        with wave.open(io.BytesIO(data), "rb") as source:
            sample_rate = source.getframerate()
            channels = source.getnchannels()
            sample_width = source.getsampwidth()
            frames = source.getnframes()
            compression = source.getcomptype()
    except (wave.Error, EOFError) as exc:
        raise InvalidAudioInput("A valid PCM WAV file is required") from exc
    if compression != "NONE" or sample_width not in {1, 2, 3, 4}:
        raise InvalidAudioInput("Only uncompressed PCM WAV audio is supported")
    if sample_rate < 8_000 or sample_rate > 48_000 or channels not in {1, 2}:
        raise InvalidAudioInput("Unsupported sample rate or channel count")
    duration = frames / sample_rate
    if duration <= 0:
        raise InvalidAudioInput("Audio contains no frames")
    if duration > max_seconds:
        raise AudioDurationExceeded("Audio duration exceeds the configured limit")
    return ValidatedWave(AudioFrame(data, "audio/wav"), duration, sample_rate, channels)
