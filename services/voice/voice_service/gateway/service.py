import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, UTC
from typing import Any, Callable
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncEngine

from voice_service.domain import CallSession, Language
from voice_service.gateway.sip import SIPServer, SIPDialog
from voice_service.states import CallState

logger = logging.getLogger("techyhr.voice.gateway_service")


@dataclass
class LiveCallSummary:
    call_id: UUID
    tenant_id: UUID
    caller: str
    callee: str
    extension: str
    ai_agent: str
    language: str
    duration_seconds: int
    current_status: str
    handover_status: str
    started_at: datetime
    events_count: int = 1


class VoiceGatewayService:
    """Coordinates SIP server, media streams, live dashboard telemetry and DB persistence."""

    _instance: "VoiceGatewayService | None" = None

    def __init__(
        self,
        sip_host: str = "0.0.0.0",
        sip_port: int = 5062,
        business_number: str = "09658634099",
        default_tenant_id: UUID = UUID("33f45006-6d99-4934-a88c-3f8c11d8a27d"),
        db_engine: AsyncEngine | None = None,
    ) -> None:
        self.sip_host = sip_host
        self.sip_port = sip_port
        self.business_number = business_number
        self.default_tenant_id = default_tenant_id
        self.db_engine = db_engine

        self.sip_server = SIPServer(
            host="127.0.0.1" if sip_host == "0.0.0.0" else sip_host,
            port=sip_port,
            business_number=business_number,
            default_tenant_id=default_tenant_id,
            db_engine=db_engine,
            on_dialog_event=self._on_sip_event,
        )
        self.live_events_subscribers: list[asyncio.Queue] = []
        self._is_running = False

    @classmethod
    def get_instance(cls, **kwargs: Any) -> "VoiceGatewayService":
        if cls._instance is None:
            cls._instance = cls(**kwargs)
        return cls._instance

    async def start(self) -> None:
        if not self._is_running:
            await self.sip_server.start()
            self._is_running = True
            logger.info("VoiceGatewayService started.")

    def _on_sip_event(self, event_name: str, payload: dict) -> None:
        logger.info(f"Gateway Event: {event_name} -> {payload}")
        for q in list(self.live_events_subscribers):
            try:
                q.put_nowait({"event": event_name, "data": payload, "timestamp": datetime.now(UTC).isoformat()})
            except Exception:
                pass

    def list_live_calls(self, tenant_id: UUID) -> list[dict[str, Any]]:
        """Returns live active call monitoring data for the Main Admin dashboard."""
        now = datetime.now(UTC)
        results: list[dict[str, Any]] = []

        for sip_call_id, dialog in self.sip_server.dialogs.items():
            if dialog.worker.tenant_id != tenant_id:
                continue

            duration = int(now.timestamp() - dialog.start_time)

            # Determine human handover status
            if dialog.state == CallState.TRANSFERRED:
                handover_status = "transferred"
            elif dialog.state == CallState.TRANSFERRING:
                handover_status = "transferring"
            else:
                handover_status = "ai_controlled"

            results.append({
                "call_id": str(dialog.call_id),
                "sip_call_id": sip_call_id,
                "caller": dialog.caller,
                "callee": dialog.callee,
                "extension": "1001",
                "ai_agent": "TechyHR Voice Receptionist",
                "language": dialog.worker.current_language.value,
                "duration": duration,
                "current_status": dialog.state.value,
                "handover_status": handover_status,
                "started_at": datetime.fromtimestamp(dialog.start_time, UTC).isoformat(),
                "ai_turns_count": dialog.worker.ai_turns_count,
            })

        return results

    async def request_handover(self, tenant_id: UUID, call_id: UUID, reason: str = "Admin requested handover") -> bool:
        """Forces human handover on an active call."""
        for dialog in self.sip_server.dialogs.values():
            if dialog.call_id == call_id and dialog.worker.tenant_id == tenant_id:
                dialog.worker.is_running = False
                dialog.state = CallState.TRANSFERRING
                await dialog.worker._speak("Transferring your call to a human specialist.", dialog.worker.current_language)
                dialog.state = CallState.TRANSFERRED
                self._on_sip_event("call_transferred", {
                    "call_id": str(call_id),
                    "extension": "1002",
                    "reason": reason,
                })
                return True
        return False

    async def end_call(self, tenant_id: UUID, call_id: UUID) -> bool:
        """Terminates an active call session."""
        for sip_call_id, dialog in list(self.sip_server.dialogs.items()):
            if dialog.call_id == call_id and dialog.worker.tenant_id == tenant_id:
                dialog.worker.stop()
                dialog.streamer.close()
                dialog.state = CallState.COMPLETED
                self.sip_server.dialogs.pop(sip_call_id, None)
                self._on_sip_event("call_ended", {
                    "call_id": str(call_id),
                    "status": "completed",
                    "reason": "Admin terminated",
                })
                return True
        return False

    def stop(self) -> None:
        self.sip_server.stop()
        self._is_running = False
