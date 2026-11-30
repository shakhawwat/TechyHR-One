from dataclasses import dataclass


@dataclass(frozen=True)
class BrilliantConfig:
    enabled: bool = False
    live_network_enabled: bool = False
    provider_name: str = "brilliant"
    simulator_account_id: str = "sim-brilliant-account"

    def __post_init__(self) -> None:
        if self.live_network_enabled:
            raise ValueError(
                "Live Brilliant networking is unavailable without verified API and authentication specifications"
            )


class BrilliantFeatureUnavailable(RuntimeError):
    pass
