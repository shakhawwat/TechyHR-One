from dataclasses import dataclass


@dataclass(frozen=True)
class VoiceServiceConfig:
    turn_timeout_seconds: float = 5.0
    store_raw_audio: bool = False
    structured_log_level: str = "INFO"

    def __post_init__(self) -> None:
        if self.turn_timeout_seconds <= 0:
            raise ValueError("turn_timeout_seconds must be positive")
        if self.store_raw_audio:
            raise ValueError("raw audio storage is not supported in Step 03")
