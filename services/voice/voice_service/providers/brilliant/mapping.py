from voice_service.providers.brilliant.models import BrilliantEventType
from voice_service.states import CallState


EVENT_STATE: dict[BrilliantEventType, CallState] = {
    BrilliantEventType.RINGING: CallState.RINGING,
    BrilliantEventType.ANSWERED: CallState.ACTIVE,
    BrilliantEventType.COMPLETED: CallState.COMPLETED,
    BrilliantEventType.MISSED: CallState.CANCELLED,
    BrilliantEventType.BUSY: CallState.CANCELLED,
    BrilliantEventType.REJECTED: CallState.CANCELLED,
    BrilliantEventType.FAILED: CallState.FAILED,
    BrilliantEventType.TRANSFER_REQUESTED: CallState.TRANSFERRING,
    BrilliantEventType.TRANSFERRED: CallState.TRANSFERRED,
}


def state_for_event(event_type: BrilliantEventType) -> CallState | None:
    return EVENT_STATE.get(event_type)
