import json
import logging
from typing import Any


class StructuredVoiceLogger:
    """Logs identifiers and lifecycle fields only; never audio or transcripts."""

    def __init__(self, logger: logging.Logger | None = None) -> None:
        self._logger = logger or logging.getLogger("techyhr.voice")

    def event(self, name: str, **safe_fields: Any) -> None:
        blocked = {"audio", "transcript", "credential", "token", "employee_details"}
        if blocked.intersection(safe_fields):
            raise ValueError("Sensitive fields are not permitted in voice logs")
        self._logger.info(json.dumps({"event": name, **safe_fields}, sort_keys=True, default=str))
