from collections.abc import Mapping
from uuid import UUID

from voice_service.domain import ActorContext, CallSession, Consent, Language
from voice_service.logging import StructuredVoiceLogger
from voice_service.ports import CallingTransport, HumanHandover
from voice_service.schemas import CallEvent, CallEventType, sanitized_metadata
from voice_service.states import CallState


class AuthenticationRequiredError(PermissionError):
    pass


class CallAccessDeniedError(PermissionError):
    pass


class CallNotFoundError(LookupError):
    pass


class InMemoryCallRepository:
    def __init__(self) -> None:
        self._sessions: dict[UUID, CallSession] = {}

    def add(self, session: CallSession) -> None:
        if session.call_id in self._sessions:
            raise ValueError("Call already exists")
        self._sessions[session.call_id] = session

    def get(self, call_id: UUID) -> CallSession | None:
        return self._sessions.get(call_id)

    def save(self, session: CallSession) -> None:
        if session.call_id not in self._sessions:
            raise CallNotFoundError("Call not found")
        self._sessions[session.call_id] = session


class InMemoryCallEventSink:
    def __init__(self) -> None:
        self.events: list[CallEvent] = []

    def append(self, event: object) -> None:
        if not isinstance(event, CallEvent):
            raise TypeError("CallEvent required")
        self.events.append(event)


class CallService:
    def __init__(
        self,
        *,
        repository: InMemoryCallRepository,
        events: InMemoryCallEventSink,
        transport: CallingTransport,
        handover: HumanHandover,
        logger: StructuredVoiceLogger | None = None,
    ) -> None:
        self._repository = repository
        self._events = events
        self._transport = transport
        self._handover = handover
        self._logger = logger or StructuredVoiceLogger()

    @staticmethod
    def _require_verified(actor: ActorContext | None) -> ActorContext:
        if actor is None or not actor.identity_verified or not actor.actor_id.strip():
            raise AuthenticationRequiredError("Verified identity is required")
        return actor

    def _authorized_session(self, call_id: UUID, actor: ActorContext | None) -> CallSession:
        verified = self._require_verified(actor)
        session = self._repository.get(call_id)
        if session is None:
            raise CallNotFoundError("Call not found")
        if session.tenant_id != verified.tenant_id:
            raise CallAccessDeniedError("Call is outside the trusted tenant context")
        return session

    def _record(
        self,
        session: CallSession,
        actor: ActorContext,
        event_type: CallEventType,
        metadata: Mapping[str, str] | None = None,
    ) -> None:
        event = CallEvent(
            tenant_id=session.tenant_id,
            call_id=session.call_id,
            event_type=event_type,
            state=session.state,
            actor_reference=actor.actor_id,
            metadata=sanitized_metadata(metadata),
        )
        self._events.append(event)
        self._logger.event(
            event.event_type.value,
            tenant_id=session.tenant_id,
            call_id=session.call_id,
            state=session.state.value,
        )

    def create_session(
        self,
        *,
        actor: ActorContext | None,
        language: Language,
        consent: Consent | None = None,
    ) -> CallSession:
        verified = self._require_verified(actor)
        session = CallSession(
            tenant_id=verified.tenant_id,
            owner_actor_id=verified.actor_id,
            owner_kind=verified.kind,
            language=language,
            consent=consent or Consent(),
        )
        self._repository.add(session)
        self._record(
            session,
            verified,
            CallEventType.SESSION_CREATED,
            {"language": session.language.value},
        )
        return session

    async def ring_session(self, call_id: UUID, actor: ActorContext | None) -> CallSession:
        verified = self._require_verified(actor)
        session = self._authorized_session(call_id, verified).transition(CallState.RINGING)
        await self._transport.ring(session)
        return self._save_state(session, verified)

    async def accept_session(self, call_id: UUID, actor: ActorContext | None) -> CallSession:
        verified = self._require_verified(actor)
        session = self._authorized_session(call_id, verified).transition(CallState.ACTIVE)
        await self._transport.accept(session)
        return self._save_state(session, verified)

    async def end_session(self, call_id: UUID, actor: ActorContext | None) -> CallSession:
        verified = self._require_verified(actor)
        session = self._authorized_session(call_id, verified).transition(CallState.COMPLETED)
        await self._transport.end(session)
        return self._save_state(session, verified)

    def cancel_session(self, call_id: UUID, actor: ActorContext | None) -> CallSession:
        verified = self._require_verified(actor)
        session = self._authorized_session(call_id, verified).transition(CallState.CANCELLED)
        return self._save_state(session, verified, {"reason_code": "cancelled_by_actor"})

    def fail_session(
        self, call_id: UUID, actor: ActorContext | None, reason_code: str
    ) -> CallSession:
        verified = self._require_verified(actor)
        session = self._authorized_session(call_id, verified).transition(CallState.FAILED)
        return self._save_state(session, verified, {"reason_code": reason_code})

    async def request_handover(
        self, call_id: UUID, actor: ActorContext | None, target_queue: str
    ) -> CallSession:
        verified = self._require_verified(actor)
        if not target_queue.strip():
            raise ValueError("target_queue is required")
        session = self._authorized_session(call_id, verified).transition(CallState.TRANSFERRING)
        self._repository.save(session)
        self._record(
            session,
            verified,
            CallEventType.HANDOVER_REQUESTED,
            {"target_queue": target_queue},
        )
        await self._handover.request(session, target_queue)
        session = session.transition(CallState.TRANSFERRED)
        return self._save_state(session, verified, {"target_queue": target_queue})

    def get_status(self, call_id: UUID, actor: ActorContext | None) -> CallSession:
        return self._authorized_session(call_id, actor)

    def _save_state(
        self,
        session: CallSession,
        actor: ActorContext,
        metadata: Mapping[str, str] | None = None,
    ) -> CallSession:
        self._repository.save(session)
        self._record(session, actor, CallEventType.STATE_CHANGED, metadata)
        return session
