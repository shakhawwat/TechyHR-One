from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from voice_service.domain import ActorKind, CallSession, Consent, Language
from voice_service.schemas import CallEventType, sanitized_metadata
from voice_service.states import CallState


class ConcurrentCallUpdateError(RuntimeError):
    pass


class PersistentCallNotFoundError(LookupError):
    pass


@dataclass(frozen=True)
class CallPersistenceOptions:
    direction: str = "inbound"
    channel: str = "browser"
    provider: str | None = None
    provider_call_id: str | None = None
    caller_ref: str | None = None
    assigned_agent_ref: str | None = None


@dataclass(frozen=True)
class PersistedCall:
    session: CallSession
    version: int
    direction: str
    channel: str
    provider: str | None
    provider_call_id: str | None
    caller_ref: str | None
    assigned_agent_ref: str | None


@dataclass(frozen=True)
class PersistedCallEvent:
    event_id: UUID
    event_type: str
    source_event_id: str | None
    created_at: datetime
    metadata: dict[str, str]


@dataclass(frozen=True)
class TransitionResult:
    call: PersistedCall
    duplicate_source_event: bool = False


class PostgresVoiceRepository:
    """RLS-bound repository; callers must supply an authorized active transaction."""

    def __init__(self, session: AsyncSession) -> None:
        if not session.in_transaction():
            raise RuntimeError("Voice persistence requires an active transaction")
        self._session = session

    async def create(
        self,
        session: CallSession,
        options: CallPersistenceOptions | None = None,
        *,
        source_event_id: str | None = None,
    ) -> PersistedCall:
        options = options or CallPersistenceOptions()
        row = (
            await self._session.execute(
                text(
                    """
                    INSERT INTO voice_call_sessions (
                        id, tenant_id, direction, channel, provider, provider_call_id,
                        status, initiated_by, initiated_by_kind, caller_ref,
                        assigned_agent_ref, language, recording_consent,
                        transcription_consent, version, created_at, updated_at
                    ) VALUES (
                        :id, :tenant_id, :direction, :channel, :provider, :provider_call_id,
                        :status, :initiated_by, :initiated_by_kind, :caller_ref,
                        :assigned_agent_ref, :language, :recording_consent,
                        :transcription_consent, 1, :created_at, :updated_at
                    )
                    RETURNING *
                    """
                ),
                {
                    "id": session.call_id,
                    "tenant_id": session.tenant_id,
                    "direction": options.direction,
                    "channel": options.channel,
                    "provider": options.provider,
                    "provider_call_id": options.provider_call_id,
                    "status": session.state.value,
                    "initiated_by": session.owner_actor_id,
                    "initiated_by_kind": session.owner_kind.value,
                    "caller_ref": options.caller_ref,
                    "assigned_agent_ref": options.assigned_agent_ref,
                    "language": session.language.value,
                    "recording_consent": session.consent.recording,
                    "transcription_consent": session.consent.transcription,
                    "created_at": session.created_at,
                    "updated_at": session.updated_at,
                },
            )
        ).mappings().one()
        await self._insert_event(
            call_id=session.call_id,
            tenant_id=session.tenant_id,
            event_type=CallEventType.SESSION_CREATED,
            metadata={"language": session.language.value, "transport": options.channel},
            source_event_id=source_event_id,
        )
        return self._map_call(row)

    async def get(self, call_id: UUID) -> PersistedCall | None:
        row = (
            await self._session.execute(
                text("SELECT * FROM voice_call_sessions WHERE id = :call_id"),
                {"call_id": call_id},
            )
        ).mappings().one_or_none()
        return self._map_call(row) if row else None

    async def require(self, call_id: UUID) -> PersistedCall:
        call = await self.get(call_id)
        if call is None:
            raise PersistentCallNotFoundError("Call not found in trusted tenant context")
        return call

    async def find_by_provider_call_id(
        self, provider: str, provider_call_id: str
    ) -> PersistedCall | None:
        row = (
            await self._session.execute(
                text(
                    """
                    SELECT * FROM voice_call_sessions
                    WHERE provider = :provider AND provider_call_id = :provider_call_id
                    """
                ),
                {"provider": provider, "provider_call_id": provider_call_id},
            )
        ).mappings().one_or_none()
        return self._map_call(row) if row else None

    async def has_source_event(self, call_id: UUID, source_event_id: str) -> bool:
        return bool(
            await self._session.scalar(
                text(
                    """
                    SELECT 1 FROM voice_call_events
                    WHERE call_id = :call_id AND source_event_id = :source_event_id
                    """
                ),
                {"call_id": call_id, "source_event_id": source_event_id},
            )
        )

    async def history(self, call_id: UUID) -> list[PersistedCallEvent]:
        rows = (
            await self._session.execute(
                text(
                    """
                    SELECT id, event_type, source_event_id, created_at, metadata
                    FROM voice_call_events
                    WHERE call_id = :call_id
                    ORDER BY created_at, id
                    """
                ),
                {"call_id": call_id},
            )
        ).mappings()
        return [
            PersistedCallEvent(
                event_id=row["id"],
                event_type=row["event_type"],
                source_event_id=row["source_event_id"],
                created_at=row["created_at"],
                metadata=dict(row["metadata"]),
            )
            for row in rows
        ]

    async def transition(
        self,
        call_id: UUID,
        target: CallState,
        *,
        expected_version: int,
        event_type: CallEventType = CallEventType.STATE_CHANGED,
        source_event_id: str | None = None,
        metadata: dict[str, str] | None = None,
    ) -> TransitionResult:
        current = await self.require(call_id)
        if source_event_id is not None:
            duplicate_exists = await self._session.scalar(
                text(
                    """
                    SELECT 1 FROM voice_call_events
                    WHERE call_id = :call_id AND source_event_id = :source_event_id
                    """
                ),
                {"call_id": call_id, "source_event_id": source_event_id},
            )
            if duplicate_exists:
                return TransitionResult(current, duplicate_source_event=True)
        transitioned = current.session.transition(target)
        safe_metadata = dict(sanitized_metadata(metadata))

        if source_event_id is not None:
            inserted = await self._insert_event(
                call_id=call_id,
                tenant_id=current.session.tenant_id,
                event_type=event_type,
                source_event_id=source_event_id,
                metadata=safe_metadata,
                state=target,
                ignore_duplicate=True,
            )
            if not inserted:
                return TransitionResult(current, duplicate_source_event=True)

        now = datetime.now(UTC)
        started_at = now if target is CallState.ACTIVE else None
        ended_at = now if target in {CallState.COMPLETED, CallState.FAILED, CallState.CANCELLED} else None
        row = (
            await self._session.execute(
                text(
                    """
                    UPDATE voice_call_sessions
                    SET status = :status,
                        version = version + 1,
                        updated_at = :updated_at,
                        started_at = COALESCE(started_at, :started_at),
                        ended_at = COALESCE(:ended_at, ended_at)
                    WHERE id = :call_id AND version = :expected_version
                    RETURNING *
                    """
                ),
                {
                    "status": target.value,
                    "updated_at": now,
                    "started_at": started_at,
                    "ended_at": ended_at,
                    "call_id": call_id,
                    "expected_version": expected_version,
                },
            )
        ).mappings().one_or_none()
        if row is None:
            raise ConcurrentCallUpdateError("Call version changed concurrently")

        if source_event_id is None:
            await self._insert_event(
                call_id=call_id,
                tenant_id=current.session.tenant_id,
                event_type=event_type,
                metadata=safe_metadata,
                state=target,
            )
        return TransitionResult(self._map_call(row))

    async def _insert_event(
        self,
        *,
        call_id: UUID,
        tenant_id: UUID,
        event_type: CallEventType,
        metadata: dict[str, str],
        source_event_id: str | None = None,
        state: CallState | None = None,
        ignore_duplicate: bool = False,
    ) -> bool:
        event_metadata = dict(metadata)
        if state is not None and "reason_code" not in event_metadata:
            event_metadata["reason_code"] = f"transition_to_{state.value}"
        sql = """
            INSERT INTO voice_call_events (
                id, tenant_id, call_id, event_type, source_event_id, created_at, metadata
            ) VALUES (
                :id, :tenant_id, :call_id, :event_type, :source_event_id,
                clock_timestamp(), CAST(:metadata AS jsonb)
            )
        """
        if ignore_duplicate:
            sql += " ON CONFLICT (tenant_id, call_id, source_event_id) WHERE source_event_id IS NOT NULL DO NOTHING"
        sql += " RETURNING id"
        import json

        inserted = await self._session.scalar(
            text(sql),
            {
                "id": uuid4(),
                "tenant_id": tenant_id,
                "call_id": call_id,
                "event_type": event_type.value,
                "source_event_id": source_event_id,
                "metadata": json.dumps(event_metadata),
            },
        )
        return inserted is not None

    @staticmethod
    def _map_call(row: Any) -> PersistedCall:
        session = CallSession(
            call_id=row["id"],
            tenant_id=row["tenant_id"],
            owner_actor_id=row["initiated_by"] or "system",
            owner_kind=ActorKind(row["initiated_by_kind"]),
            language=Language(row["language"]),
            consent=Consent(
                recording=row["recording_consent"],
                transcription=row["transcription_consent"],
            ),
            state=CallState(row["status"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )
        return PersistedCall(
            session=session,
            version=row["version"],
            direction=row["direction"],
            channel=row["channel"],
            provider=row["provider"],
            provider_call_id=row["provider_call_id"],
            caller_ref=row["caller_ref"],
            assigned_agent_ref=row["assigned_agent_ref"],
        )
