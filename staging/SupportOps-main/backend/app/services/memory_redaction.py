import re
from dataclasses import dataclass
from typing import Any

from app.core.exceptions import BusinessRuleError


SECRET_KEYS = {
    "password",
    "passwd",
    "secret",
    "api_key",
    "apikey",
    "token",
    "access_token",
    "refresh_token",
    "authorization",
    "private_key",
    "card_number",
    "cvv",
    "cvc",
    "bank_account",
    "routing_number",
}
PROHIBITED_MEMORY_KEYS = {
    "race",
    "ethnicity",
    "religion",
    "political_views",
    "sexual_orientation",
    "health_condition",
    "disability",
    "biometric_identifier",
    "criminal_history",
    "home_address",
    "financial_account",
    "password",
    "credential",
    "income",
    "creditworthiness",
    "vulnerability",
}
PROHIBITED_TEXT_PATTERNS = (
    re.compile(r"\b(?:race|ethnicity|religion|political|sexual orientation)\b", re.I),
    re.compile(r"\b(?:diagnosed|medical condition|disability)\b", re.I),
    re.compile(r"\b(?:credit score|income level|criminal history)\b", re.I),
)
REDACTION_PATTERNS = (
    re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]{12,}\b", re.I),
    re.compile(r"\b(?:password|passwd|pwd)\s*[:=]\s*\S+", re.I),
    re.compile(r"\b(?:api[_-]?key|access[_-]?token|secret)\s*[:=]\s*\S+", re.I),
    re.compile(r"-----BEGIN\s+[A-Z ]*PRIVATE KEY-----.*?-----END\s+[A-Z ]*PRIVATE KEY-----", re.I | re.S),
    re.compile(r"\b\d{13,19}\b"),
    re.compile(r"\b(?:cvv|cvc)\s*[:=]?\s*\d{3,4}\b", re.I),
    re.compile(r"\b(?:bank account|account number)\s*[:=]?\s*\d{6,17}\b", re.I),
    re.compile(r"\b(?:verification|auth(?:entication)? code)\s*[:=]?\s*\d{4,8}\b", re.I),
)


@dataclass(frozen=True)
class RedactionResult:
    value: Any
    redaction_count: int
    rejection_reason: str | None = None


class MemoryRedactionService:
    replacement = "[REDACTED]"

    def redact_text(self, value: str | None) -> RedactionResult:
        if value is None:
            return RedactionResult(value="", redaction_count=0)

        redacted = value
        count = 0
        for pattern in REDACTION_PATTERNS:
            redacted, replacements = pattern.subn(self.replacement, redacted)
            count += replacements
        return RedactionResult(value=redacted, redaction_count=count)

    def sanitize_metadata(self, metadata: dict[str, Any] | None) -> RedactionResult:
        if not metadata:
            return RedactionResult(value={}, redaction_count=0)

        sanitized: dict[str, Any] = {}
        redactions = 0
        for key, value in metadata.items():
            if key.lower() in SECRET_KEYS:
                sanitized[key] = self.replacement
                redactions += 1
                continue
            result = self._sanitize_value(value)
            sanitized[key] = result.value
            redactions += result.redaction_count
        return RedactionResult(value=sanitized, redaction_count=redactions)

    def detect_prohibited_memory(
        self,
        *,
        memory_type: str,
        memory_key: str,
        memory_value: dict[str, Any],
    ) -> str | None:
        normalized = f"{memory_type} {memory_key}".lower()
        if any(key in normalized for key in PROHIBITED_MEMORY_KEYS):
            return "Memory contains a prohibited sensitive category."
        for key, value in memory_value.items():
            key_text = str(key).lower()
            if any(prohibited in key_text for prohibited in PROHIBITED_MEMORY_KEYS):
                return "Memory contains a prohibited sensitive category."
            if isinstance(value, str):
                for pattern in PROHIBITED_TEXT_PATTERNS:
                    if pattern.search(value):
                        return "Memory contains a prohibited sensitive category."
        return None

    def validate_memory_value(
        self,
        *,
        memory_type: str,
        memory_key: str,
        memory_value: dict[str, Any],
    ) -> RedactionResult:
        rejection = self.detect_prohibited_memory(
            memory_type=memory_type,
            memory_key=memory_key,
            memory_value=memory_value,
        )
        if rejection is not None:
            raise BusinessRuleError(rejection)
        return self.sanitize_metadata(memory_value)

    def _sanitize_value(self, value: Any) -> RedactionResult:
        if isinstance(value, str):
            return self.redact_text(value)
        if isinstance(value, dict):
            return self.sanitize_metadata(value)
        if isinstance(value, list):
            sanitized = []
            redactions = 0
            for item in value:
                result = self._sanitize_value(item)
                sanitized.append(result.value)
                redactions += result.redaction_count
            return RedactionResult(value=sanitized, redaction_count=redactions)
        return RedactionResult(value=value, redaction_count=0)
