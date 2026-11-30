import os
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class LocalAIConfig:
    local_speech_only: bool = True
    cpu_threads: int = 4
    timeout_seconds: float = 15.0
    max_audio_seconds: float = 30.0
    max_audio_bytes: int = 10 * 1024 * 1024
    max_input_characters: int = 500
    max_output_characters: int = 320
    stt_model_path: Path = Path("models/faster-whisper-small")
    stt_allowed_paths: tuple[Path, ...] = field(
        default_factory=lambda: (Path("models/faster-whisper-small"),)
    )
    piper_models: dict[str, Path] = field(default_factory=dict)
    groq_enabled: bool = False
    groq_api_key: str | None = field(default=None, repr=False)
    groq_model: str = "openai/gpt-oss-20b"
    groq_model_allowlist: tuple[str, ...] = ("openai/gpt-oss-20b",)
    groq_timeout_seconds: float = 15.0
    groq_max_output_tokens: int = 96
    groq_base_url: str = "https://api.groq.com/openai/v1"

    def __post_init__(self) -> None:
        if not self.local_speech_only:
            raise ValueError("STT and TTS must remain local-only")
        if self.cpu_threads < 1 or self.cpu_threads > 12:
            raise ValueError("cpu_threads must be between 1 and 12")
        if self.timeout_seconds <= 0 or self.max_audio_seconds <= 0:
            raise ValueError("Timeout and audio duration limits must be positive")
        if self.max_audio_bytes <= 0 or self.max_input_characters <= 0:
            raise ValueError("Input limits must be positive")
        if self.groq_base_url != "https://api.groq.com/openai/v1":
            raise ValueError("Groq base URL is fixed to the official HTTPS API")
        if self.groq_model not in self.groq_model_allowlist:
            raise ValueError("Groq model is not allowlisted")
        if not 0 < self.groq_timeout_seconds <= 120:
            raise ValueError("Groq timeout must be between 0 and 120 seconds")
        if not 1 <= self.groq_max_output_tokens <= 320:
            raise ValueError("Groq output token limit must be between 1 and 320")

    @classmethod
    def from_env(cls, **overrides: object) -> "LocalAIConfig":
        enabled_value = os.environ.get("GROQ_ENABLED", "false").strip().casefold()
        if enabled_value not in {"true", "false", "1", "0"}:
            raise ValueError("GROQ_ENABLED must be true or false")
        values: dict[str, object] = {
            "groq_enabled": enabled_value in {"true", "1"},
            "groq_api_key": os.environ.get("GROQ_API_KEY") or None,
            "groq_model": os.environ.get("GROQ_MODEL", "openai/gpt-oss-20b"),
            "groq_timeout_seconds": float(os.environ.get("GROQ_TIMEOUT_SECONDS", "15")),
            "groq_max_output_tokens": int(os.environ.get("GROQ_MAX_OUTPUT_TOKENS", "96")),
        }
        values.update(overrides)
        return cls(**values)
