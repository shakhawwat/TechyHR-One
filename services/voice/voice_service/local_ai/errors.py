class LocalAIError(RuntimeError):
    pass


class LocalModelUnavailable(LocalAIError):
    pass


class InvalidAudioInput(LocalAIError):
    pass


class AudioDurationExceeded(LocalAIError):
    pass


class UnsupportedVoiceLanguage(LocalAIError):
    pass


class LocalInferenceTimeout(LocalAIError):
    pass


class LocalInferenceCancelled(LocalAIError):
    pass


class LocalSynthesisError(LocalAIError):
    pass


class GroqConfigurationError(LocalAIError):
    pass


class GroqAPIError(LocalAIError):
    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class GroqRateLimitError(GroqAPIError):
    pass


class GroqResponseError(GroqAPIError):
    pass
