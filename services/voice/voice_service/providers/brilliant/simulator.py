from datetime import UTC, datetime, timedelta

from voice_service.providers.brilliant.models import BrilliantEventType, BrilliantProviderEvent
from voice_service.providers.brilliant.security import SimulatorEventAuthority


class BrilliantSimulator:
    EXTENSIONS = {
        "1001": "hr_caller",
        "1002": "hr_support_agent",
        "1003": "customer_support_agent",
        "1004": "supervisor",
    }

    def __init__(
        self,
        authority: SimulatorEventAuthority,
        *,
        account_id: str = "sim-brilliant-account",
        call_namespace: str = "sim-brilliant",
        base_time: datetime = datetime(2026, 11, 19, 9, 0, tzinfo=UTC),
    ) -> None:
        self.authority = authority
        self.account_id = account_id
        self.call_namespace = call_namespace
        self.base_time = base_time
        self._call_counter = 0

    def _new_call_id(self) -> str:
        self._call_counter += 1
        return f"{self.call_namespace}-{self._call_counter:06d}"

    def _events(
        self,
        types: list[BrilliantEventType],
        *,
        extension: str = "1001",
        target_extension: str = "1003",
    ) -> list[BrilliantProviderEvent]:
        call_id = self._new_call_id()
        return [
            BrilliantProviderEvent(
                account_id=self.account_id,
                event_id=f"sim-event-{self._call_counter:06d}-{index:02d}",
                provider_call_id=call_id,
                event_type=event_type,
                occurred_at=self.base_time + timedelta(seconds=index),
                extension=extension,
                target_extension=target_extension,
            )
            for index, event_type in enumerate(types, start=1)
        ]

    def incoming_completed(self) -> list[BrilliantProviderEvent]:
        return self._events(
            [
                BrilliantEventType.INCOMING,
                BrilliantEventType.RINGING,
                BrilliantEventType.ANSWERED,
                BrilliantEventType.COMPLETED,
            ]
        )

    def outgoing_completed(self) -> list[BrilliantProviderEvent]:
        return self._events(
            [
                BrilliantEventType.OUTGOING_CREATED,
                BrilliantEventType.RINGING,
                BrilliantEventType.ANSWERED,
                BrilliantEventType.COMPLETED,
            ],
            extension="1003",
            target_extension="1001",
        )

    def missed(self) -> list[BrilliantProviderEvent]:
        return self._events(
            [BrilliantEventType.INCOMING, BrilliantEventType.RINGING, BrilliantEventType.MISSED]
        )

    def busy(self) -> list[BrilliantProviderEvent]:
        return self._events(
            [BrilliantEventType.OUTGOING_CREATED, BrilliantEventType.RINGING, BrilliantEventType.BUSY]
        )

    def rejected(self) -> list[BrilliantProviderEvent]:
        return self._events(
            [BrilliantEventType.INCOMING, BrilliantEventType.RINGING, BrilliantEventType.REJECTED]
        )

    def failed(self) -> list[BrilliantProviderEvent]:
        return self._events([BrilliantEventType.INCOMING, BrilliantEventType.FAILED])

    def transferred(self) -> list[BrilliantProviderEvent]:
        return self._events(
            [
                BrilliantEventType.INCOMING,
                BrilliantEventType.RINGING,
                BrilliantEventType.ANSWERED,
                BrilliantEventType.TRANSFER_REQUESTED,
                BrilliantEventType.TRANSFERRED,
            ],
            target_extension="1004",
        )

    @staticmethod
    def duplicate(events: list[BrilliantProviderEvent]) -> list[BrilliantProviderEvent]:
        return [*events, events[-1]]

    @staticmethod
    def out_of_order(events: list[BrilliantProviderEvent]) -> list[BrilliantProviderEvent]:
        if len(events) < 3:
            raise ValueError("At least three events are required")
        return [events[0], events[2], events[1], *events[3:]]
