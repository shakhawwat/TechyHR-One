from enum import StrEnum


class CallState(StrEnum):
    CREATED = "created"
    RINGING = "ringing"
    ACTIVE = "active"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    TRANSFERRING = "transferring"
    TRANSFERRED = "transferred"


ALLOWED_TRANSITIONS: dict[CallState, frozenset[CallState]] = {
    CallState.CREATED: frozenset({CallState.RINGING, CallState.CANCELLED, CallState.FAILED}),
    CallState.RINGING: frozenset({CallState.ACTIVE, CallState.CANCELLED, CallState.FAILED}),
    CallState.ACTIVE: frozenset(
        {CallState.COMPLETED, CallState.CANCELLED, CallState.FAILED, CallState.TRANSFERRING}
    ),
    CallState.TRANSFERRING: frozenset(
        {CallState.TRANSFERRED, CallState.ACTIVE, CallState.CANCELLED, CallState.FAILED}
    ),
    CallState.TRANSFERRED: frozenset({CallState.COMPLETED, CallState.FAILED}),
    CallState.COMPLETED: frozenset(),
    CallState.FAILED: frozenset(),
    CallState.CANCELLED: frozenset(),
}


class InvalidCallTransition(ValueError):
    pass


def require_transition(current: CallState, target: CallState) -> None:
    if target not in ALLOWED_TRANSITIONS[current]:
        raise InvalidCallTransition(f"Invalid call transition: {current.value} -> {target.value}")
