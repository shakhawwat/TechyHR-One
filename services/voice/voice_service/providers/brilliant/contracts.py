from dataclasses import dataclass
from typing import Protocol

from voice_service.providers.brilliant.config import BrilliantFeatureUnavailable


class ProviderEventVerifier(Protocol):
    """Future provider-specified webhook verification boundary."""

    def verify(self, headers: dict[str, str], body: bytes) -> None: ...


class BrilliantCdrImporter(Protocol):
    """Intentionally unspecified until an official CSV schema or safe sample exists."""

    def parse(self, content: str) -> list[object]: ...


@dataclass(frozen=True)
class AIMediaReadiness:
    media_capability_verified: bool = False
    integration_enabled: bool = False

    def require_media_interface(self) -> None:
        if not self.media_capability_verified or not self.integration_enabled:
            raise BrilliantFeatureUnavailable(
                "Real-time Brilliant media access is unverified and disabled"
            )
