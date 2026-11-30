import re
from dataclasses import dataclass
from uuid import UUID

from voice_service.providers.brilliant.models import BrilliantEventType, BrilliantProviderEvent


ACCOUNT_PATTERN = re.compile(r"^[a-z][a-z0-9-]{2,63}$")
CALL_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{2,127}$")
EVENT_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{2,127}$")
EXTENSION_PATTERN = re.compile(r"^[0-9]{3,8}$")


class BrilliantSecurityError(PermissionError):
    pass


class UnknownProviderAccount(BrilliantSecurityError):
    pass


class SpoofedTenantError(BrilliantSecurityError):
    pass


class UntrustedProviderEvent(BrilliantSecurityError):
    pass


@dataclass(frozen=True)
class ProviderAccountMapping:
    account_id: str
    tenant_id: UUID

    def __post_init__(self) -> None:
        if not ACCOUNT_PATTERN.fullmatch(self.account_id):
            raise ValueError("Unsupported provider account identifier")


class ProviderAccountRegistry:
    def __init__(self, mappings: list[ProviderAccountMapping]) -> None:
        self._tenant_by_account = {mapping.account_id: mapping.tenant_id for mapping in mappings}
        if len(self._tenant_by_account) != len(mappings):
            raise ValueError("Provider account mappings must be unique")

    def resolve(self, account_id: str, trusted_tenant_id: UUID) -> UUID:
        tenant_id = self._tenant_by_account.get(account_id)
        if tenant_id is None:
            raise UnknownProviderAccount("Unknown Brilliant provider account")
        if tenant_id != trusted_tenant_id:
            raise SpoofedTenantError("Provider account is not owned by the trusted tenant")
        return tenant_id


class SimulatorEventAuthority:
    """Process-local authority; no external request can manufacture its proof object."""

    class _Proof:
        pass

    def __init__(self) -> None:
        self._proof = self._Proof()

    @property
    def proof(self) -> object:
        return self._proof

    def verify(self, proof: object) -> None:
        if proof is not self._proof:
            raise UntrustedProviderEvent(
                "Only internally generated simulator events are accepted in Step 05"
            )


def validate_event(event: BrilliantProviderEvent) -> None:
    if not isinstance(event.event_type, BrilliantEventType):
        raise ValueError("Unknown provider event type")
    if not ACCOUNT_PATTERN.fullmatch(event.account_id):
        raise ValueError("Malformed provider account identifier")
    if not CALL_ID_PATTERN.fullmatch(event.provider_call_id):
        raise ValueError("Malformed provider call identifier")
    if not EVENT_ID_PATTERN.fullmatch(event.event_id):
        raise ValueError("Malformed provider event identifier")
    for extension in (event.extension, event.target_extension):
        if extension is not None and not EXTENSION_PATTERN.fullmatch(extension):
            raise ValueError("Malformed extension identifier")
    if len(repr(event)) > 2048:
        raise ValueError("Provider event exceeds local size limit")
