import asyncio
import json
import re
import socket
import urllib.error
import urllib.request
from dataclasses import dataclass
from importlib.resources import files
from typing import Callable

from voice_service.domain import Language
from voice_service.local_ai.config import LocalAIConfig
from voice_service.local_ai.errors import (
    GroqAPIError,
    GroqConfigurationError,
    GroqRateLimitError,
    GroqResponseError,
    LocalInferenceTimeout,
)


HANDOVER_TERMS = {
    Language.ENGLISH: ("human", "agent", "representative", "person"),
    Language.BANGLA: ("মানুষ", "এজেন্ট", "প্রতিনিধি", "কর্মকর্তা"),
}
SENSITIVE_PATTERN = re.compile(
    r"(?i)\b(password|secret|api[ _-]?key|bank account|salary of|employee record)\b"
)


@dataclass(frozen=True)
class ResponseDecision:
    text: str
    request_handover: bool = False
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None


def sanitize_user_text(text: str, maximum: int) -> str:
    normalized = " ".join(text.split())[:maximum]
    return SENSITIVE_PATTERN.sub("[REDACTED]", normalized)


class DeterministicFAQEngine:
    def __init__(self, config: LocalAIConfig) -> None:
        self.config = config
        self._faq = json.loads(files("voice_service.local_ai").joinpath("faq.json").read_text())

    async def decide(self, text: str, language: Language) -> ResponseDecision:
        cleaned = sanitize_user_text(text, self.config.max_input_characters)
        lowered = cleaned.casefold()
        if any(term in lowered for term in HANDOVER_TERMS[language]):
            message = (
                "I will route you to a human representative."
                if language is Language.ENGLISH
                else "আমি আপনাকে একজন মানব প্রতিনিধির কাছে পাঠাচ্ছি।"
            )
            return ResponseDecision(message, True)
        for phrase, answer in self._faq[language.value].items():
            if phrase.casefold() in lowered:
                return ResponseDecision(answer[: self.config.max_output_characters])
        fallback = (
            "I can answer approved HR or support FAQs, or connect you to a human."
            if language is Language.ENGLISH
            else "আমি অনুমোদিত এইচআর বা সহায়তা প্রশ্নের উত্তর দিতে পারি, অথবা মানব প্রতিনিধির কাছে পাঠাতে পারি।"
        )
        return ResponseDecision(fallback[: self.config.max_output_characters])

    async def respond(self, text: str, language: Language) -> str:
        return (await self.decide(text, language)).text


def bounded_text(text: str, maximum: int) -> str:
    normalized = " ".join(text.split())
    if len(normalized) <= maximum:
        return normalized
    shortened = normalized[: maximum + 1].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return shortened or normalized[:maximum]


class GroqResponseEngine:
    """One bounded Groq chat completion with no retry or provider fallback."""

    def __init__(
        self,
        config: LocalAIConfig,
        *,
        urlopen: Callable[..., object] = urllib.request.urlopen,
    ) -> None:
        self.config = config
        self._urlopen = urlopen

    async def decide(self, text: str, language: Language) -> ResponseDecision:
        if not self.config.groq_enabled:
            raise GroqConfigurationError("Groq is disabled")
        if not self.config.groq_api_key:
            raise GroqConfigurationError("GROQ_API_KEY is required")
        cleaned = sanitize_user_text(text, self.config.max_input_characters)
        handover = any(term in cleaned.casefold() for term in HANDOVER_TERMS[language])
        if handover:
            return await DeterministicFAQEngine(self.config).decide(cleaned, language)
        if SENSITIVE_PATTERN.search(text):
            message = (
                "Please use the authenticated HR channel for confidential information."
                if language is Language.ENGLISH
                else "গোপনীয় তথ্যের জন্য অনুগ্রহ করে প্রমাণীকৃত এইচআর চ্যানেল ব্যবহার করুন।"
            )
            return ResponseDecision(message)
        language_name = "English" if language is Language.ENGLISH else "Bangla"
        payload = json.dumps(
            {
                "model": self.config.groq_model,
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            f"Reply in {language_name} using at most two short sentences suitable "
                            "for speech. Give only general HR or customer-support guidance. Never "
                            "claim to access employee records and never make payroll, leave, hiring, "
                            "termination, or employment decisions. Direct private matters to an "
                            "authenticated channel."
                        ),
                    },
                    {"role": "user", "content": cleaned},
                ],
                "max_completion_tokens": self.config.groq_max_output_tokens,
                "reasoning_effort": "low",
                "reasoning_format": "hidden",
                "temperature": 0.2,
                "stream": False,
            }
        ).encode("utf-8")

        def request() -> ResponseDecision:
            url = f"{self.config.groq_base_url}/chat/completions"
            http_request = urllib.request.Request(
                url,
                data=payload,
                headers={
                    "Authorization": f"Bearer {self.config.groq_api_key}",
                    "Content-Type": "application/json",
                    "User-Agent": "TechyHR-One/0.1",
                },
                method="POST",
            )
            try:
                with self._urlopen(
                    http_request, timeout=self.config.groq_timeout_seconds
                ) as response:
                    body = response.read(1024 * 1024 + 1)
                    if len(body) > 1024 * 1024:
                        raise GroqResponseError("Groq response exceeded 1 MiB")
                    result = json.loads(body)
            except urllib.error.HTTPError as exc:
                status = exc.code
                if status == 429:
                    raise GroqRateLimitError(
                        "Groq rate limit reached", status_code=status
                    ) from exc
                if status in {401, 403}:
                    message = "Groq authentication or authorization failed"
                elif status == 404:
                    message = "Groq endpoint or model was not found"
                elif 500 <= status <= 599:
                    message = "Groq service is unavailable"
                else:
                    message = "Groq request was rejected"
                raise GroqAPIError(message, status_code=status) from exc
            except (urllib.error.URLError, socket.timeout, TimeoutError) as exc:
                raise GroqAPIError("Groq network request failed") from exc
            except (json.JSONDecodeError, UnicodeDecodeError) as exc:
                raise GroqResponseError("Groq returned malformed JSON") from exc

            try:
                value = result["choices"][0]["message"]["content"]
                if not isinstance(value, str) or not value.strip():
                    raise TypeError
                usage = result.get("usage", {})
                if not isinstance(usage, dict):
                    usage = {}
            except (KeyError, IndexError, TypeError) as exc:
                raise GroqResponseError("Groq returned an invalid completion") from exc

            def token(name: str) -> int | None:
                value = usage.get(name)
                return value if isinstance(value, int) and not isinstance(value, bool) else None

            return ResponseDecision(
                bounded_text(value, self.config.max_output_characters),
                prompt_tokens=token("prompt_tokens"),
                completion_tokens=token("completion_tokens"),
                total_tokens=token("total_tokens"),
            )

        try:
            return await asyncio.wait_for(
                asyncio.to_thread(request), self.config.groq_timeout_seconds
            )
        except TimeoutError as exc:
            raise LocalInferenceTimeout("Groq response timed out") from exc

    async def respond(self, text: str, language: Language) -> str:
        return (await self.decide(text, language)).text
