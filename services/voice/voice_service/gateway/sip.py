import asyncio
import logging
import re
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable
from uuid import UUID, uuid4

from voice_service.domain import ActorKind, CallSession, Consent, Language
from voice_service.gateway.agent_worker import VoiceAgentWorker
from voice_service.gateway.rtp import AudioCodec, RTPStreamer
from voice_service.gateway.vad import EnergyVAD
from voice_service.states import CallState

logger = logging.getLogger("techyhr.voice.sip")


@dataclass
class SIPMessage:
    is_response: bool
    method: str = ""
    uri: str = ""
    status_code: int = 0
    status_phrase: str = ""
    headers: dict[str, str] = field(default_factory=dict)
    body: str = ""

    def get_header(self, name: str, default: str = "") -> str:
        for k, v in self.headers.items():
            if k.lower() == name.lower():
                return v
        return default

    def encode(self) -> bytes:
        lines: list[str] = []
        if self.is_response:
            lines.append(f"SIP/2.0 {self.status_code} {self.status_phrase}")
        else:
            lines.append(f"{self.method} {self.uri} SIP/2.0")

        headers_copy = dict(self.headers)
        body_bytes = self.body.encode("utf-8")
        headers_copy["Content-Length"] = str(len(body_bytes))

        for k, v in headers_copy.items():
            lines.append(f"{k}: {v}")

        lines.append("")
        header_text = "\r\n".join(lines) + "\r\n"
        return header_text.encode("utf-8") + body_bytes

    @classmethod
    def decode(cls, raw: bytes) -> "SIPMessage":
        text_content = raw.decode("utf-8", errors="replace")
        parts = text_content.split("\r\n\r\n", 1)
        header_section = parts[0]
        body = parts[1] if len(parts) > 1 else ""

        header_lines = header_section.split("\r\n")
        first_line = header_lines[0].strip()

        if first_line.startswith("SIP/2.0"):
            is_response = True
            tokens = first_line.split(" ", 2)
            status_code = int(tokens[1])
            status_phrase = tokens[2] if len(tokens) > 2 else ""
            method, uri = "", ""
        else:
            is_response = False
            tokens = first_line.split(" ", 2)
            method = tokens[0]
            uri = tokens[1] if len(tokens) > 1 else ""
            status_code = 0
            status_phrase = ""

        headers: dict[str, str] = {}
        for line in header_lines[1:]:
            if ":" in line:
                name, val = line.split(":", 1)
                headers[name.strip()] = val.strip()

        return cls(
            is_response=is_response,
            method=method,
            uri=uri,
            status_code=status_code,
            status_phrase=status_phrase,
            headers=headers,
            body=body,
        )


def parse_sdp_audio(sdp_text: str) -> tuple[str, int, list[int]]:
    """Extracts remote IP, audio port, and supported payload types from SDP."""
    remote_ip = "127.0.0.1"
    audio_port = 0
    payload_types: list[int] = []

    for line in sdp_text.splitlines():
        line = line.strip()
        if line.startswith("c=IN IP4 "):
            remote_ip = line.split(" ")[2]
        elif line.startswith("m=audio "):
            tokens = line.split(" ")
            audio_port = int(tokens[1])
            for pt in tokens[3:]:
                try:
                    payload_types.append(int(pt))
                except ValueError:
                    pass

    return remote_ip, audio_port, payload_types


def build_sdp_answer(local_ip: str, local_port: int, codec: AudioCodec) -> str:
    """Builds standard RFC 4566 SDP answer."""
    pt = int(codec)
    codec_name = "PCMU/8000" if codec == AudioCodec.PCMU else ("PCMA/8000" if codec == AudioCodec.PCMA else "L16/16000")
    lines = [
        "v=0",
        f"o=TechyHR-PBX {random_id()} 1 IN IP4 {local_ip}",
        "s=TechyHR Voice Call",
        f"c=IN IP4 {local_ip}",
        "t=0 0",
        f"m=audio {local_port} RTP/AVP {pt}",
        f"a=rtpmap:{pt} {codec_name}",
        "a=sendrecv",
    ]
    return "\r\n".join(lines) + "\r\n"


def random_id() -> str:
    return uuid.uuid4().hex[:12]


@dataclass
class SIPDialog:
    call_id: UUID
    sip_call_id: str
    caller: str
    callee: str
    remote_ip: str
    remote_sip_port: int
    remote_rtp_port: int
    local_rtp_port: int
    codec: AudioCodec
    streamer: RTPStreamer
    vad: EnergyVAD
    worker: VoiceAgentWorker
    state: CallState = CallState.RINGING
    from_header: str = ""
    to_header: str = ""
    cseq: str = ""
    start_time: float = field(default_factory=time.time)


class SIPServer:
    """Production-grade asynchronous SIP 2.0 UDP server for TechyHR One Voice Gateway."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 5062,
        advertised_host: str | None = None,
        business_number: str = "09658634099",
        default_tenant_id: UUID = UUID("33f45006-6d99-4934-a88c-3f8c11d8a27d"),
        db_engine=None,
        on_dialog_event: Callable[[str, dict], None] | None = None,
    ) -> None:
        self.host = host
        self.port = port
        self.advertised_host = advertised_host or (host if host != "0.0.0.0" else "127.0.0.1")
        self.business_number = business_number
        self.default_tenant_id = default_tenant_id
        self.db_engine = db_engine
        self.on_dialog_event = on_dialog_event

        self._transport: asyncio.DatagramTransport | None = None
        self.dialogs: dict[str, SIPDialog] = {}
        self.registered_extensions: dict[str, tuple[str, int]] = {}
        self.is_running = False

    async def start(self) -> None:
        loop = asyncio.get_running_loop()

        class SIPProtocol(asyncio.DatagramProtocol):
            def __init__(self, server: "SIPServer"):
                self.server = server

            def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
                asyncio.create_task(self.server._handle_datagram(data, addr))

            def error_received(self, exc: Exception) -> None:
                logger.error(f"SIP UDP socket error: {exc}")

        transport, _ = await loop.create_datagram_endpoint(
            lambda: SIPProtocol(self),
            local_addr=(self.host, self.port),
        )
        self._transport = transport
        self.port = transport.get_extra_info("sockname")[1]
        self.is_running = True
        logger.info(f"SIP Server listening on {self.host}:{self.port} (Business Number: {self.business_number})")

    async def _handle_datagram(self, data: bytes, addr: tuple[str, int]) -> None:
        try:
            msg = SIPMessage.decode(data)
            if not msg.is_response:
                await self._handle_request(msg, addr)
        except Exception as e:
            logger.error(f"Error handling SIP message from {addr}: {e}", exc_info=True)

    async def _handle_request(self, msg: SIPMessage, addr: tuple[str, int]) -> None:
        method = msg.method.upper()

        if method == "REGISTER":
            await self._handle_register(msg, addr)
        elif method == "OPTIONS":
            await self._handle_options(msg, addr)
        elif method == "INVITE":
            await self._handle_invite(msg, addr)
        elif method == "ACK":
            await self._handle_ack(msg, addr)
        elif method == "BYE":
            await self._handle_bye(msg, addr)
        elif method == "CANCEL":
            await self._handle_cancel(msg, addr)
        elif method == "REFER":
            await self._handle_refer(msg, addr)
        else:
            # 501 Not Implemented
            resp = SIPMessage(
                is_response=True,
                status_code=501,
                status_phrase="Not Implemented",
                headers={
                    "Via": msg.get_header("Via"),
                    "From": msg.get_header("From"),
                    "To": msg.get_header("To"),
                    "Call-ID": msg.get_header("Call-ID"),
                    "CSeq": msg.get_header("CSeq"),
                },
            )
            self._send_sip(resp, addr)

    async def _handle_options(self, msg: SIPMessage, addr: tuple[str, int]) -> None:
        """Handles SIP OPTIONS keepalive and capability queries."""
        to_header = msg.get_header("To")
        if ";tag=" not in to_header:
            to_header = f"{to_header};tag={random_id()}"
        resp = SIPMessage(
            is_response=True,
            status_code=200,
            status_phrase="OK",
            headers={
                "Via": msg.get_header("Via"),
                "From": msg.get_header("From"),
                "To": to_header,
                "Call-ID": msg.get_header("Call-ID"),
                "CSeq": msg.get_header("CSeq"),
                "Contact": f"<sip:{self.business_number}@{self.advertised_host}:{self.port}>",
                "Allow": "INVITE, ACK, CANCEL, OPTIONS, BYE, REFER",
                "Supported": "replaces",
                "Accept": "application/sdp",
            },
        )
        self._send_sip(resp, addr)
        logger.debug(f"SIP OPTIONS 200 OK sent to {addr}")

    async def _handle_register(self, msg: SIPMessage, addr: tuple[str, int]) -> None:
        to_header = msg.get_header("To")
        match = re.search(r"sip:([0-9a-zA-Z_\-]+)@", to_header)
        ext = match.group(1) if match else "1001"
        self.registered_extensions[ext] = addr
        logger.info(f"Extension {ext} registered from {addr[0]}:{addr[1]}")

        resp = SIPMessage(
            is_response=True,
            status_code=200,
            status_phrase="OK",
            headers={
                "Via": msg.get_header("Via"),
                "From": msg.get_header("From"),
                "To": msg.get_header("To") + ";tag=" + random_id(),
                "Call-ID": msg.get_header("Call-ID"),
                "CSeq": msg.get_header("CSeq"),
                "Contact": msg.get_header("Contact", f"<sip:{ext}@{addr[0]}:{addr[1]}>"),
                "Expires": "3600",
            },
        )
        self._send_sip(resp, addr)

    async def _handle_invite(self, msg: SIPMessage, addr: tuple[str, int]) -> None:
        sip_call_id = msg.get_header("Call-ID")
        from_hdr = msg.get_header("From")
        to_hdr = msg.get_header("To")

        caller_match = re.search(r"sip:([+0-9a-zA-Z_\-]+)@", from_hdr)
        caller = caller_match.group(1) if caller_match else "unknown_caller"

        callee_match = re.search(r"sip:([+0-9a-zA-Z_\-]+)@", to_hdr)
        callee = callee_match.group(1) if callee_match else self.business_number

        # 1. 100 Trying
        trying = SIPMessage(
            is_response=True,
            status_code=100,
            status_phrase="Trying",
            headers={
                "Via": msg.get_header("Via"),
                "From": from_hdr,
                "To": to_hdr,
                "Call-ID": sip_call_id,
                "CSeq": msg.get_header("CSeq"),
            },
        )
        self._send_sip(trying, addr)

        # Parse SDP
        remote_ip, remote_rtp_port, pts = parse_sdp_audio(msg.body)
        codec = AudioCodec.PCMA if AudioCodec.PCMA in pts else AudioCodec.PCMU

        # 2. 180 Ringing
        to_tag = random_id()
        ringing = SIPMessage(
            is_response=True,
            status_code=180,
            status_phrase="Ringing",
            headers={
                "Via": msg.get_header("Via"),
                "From": from_hdr,
                "To": f"{to_hdr};tag={to_tag}",
                "Call-ID": sip_call_id,
                "CSeq": msg.get_header("CSeq"),
            },
        )
        self._send_sip(ringing, addr)

        # 3. Setup RTP Streamer and VAD
        call_id = uuid4()
        effective_remote_ip = addr[0] if remote_ip in ("127.0.0.1", "0.0.0.0", "localhost") else remote_ip
        streamer = RTPStreamer(
            local_host=self.host,
            local_port=0,
            remote_host=effective_remote_ip,
            remote_port=remote_rtp_port,
            codec=codec,
        )
        local_rtp_port = await streamer.start()

        vad = EnergyVAD()
        streamer.on_audio_frame = vad.process_frame

        session = CallSession(
            call_id=call_id,
            tenant_id=self.default_tenant_id,
            owner_actor_id=f"sip:{caller}",
            owner_kind=ActorKind.PUBLIC_CALLER,
            language=Language.BANGLA if "bn" in callee.lower() else Language.ENGLISH,
            consent=Consent(recording=True, transcription=True),
        )

        def on_status_change(status: str) -> None:
            if self.on_dialog_event:
                self.on_dialog_event("status_changed", {"call_id": str(call_id), "status": status})

        def on_transfer(extension: str, reason: str) -> None:
            dialog = self.dialogs.get(sip_call_id)
            if dialog:
                dialog.state = CallState.TRANSFERRED
            if self.on_dialog_event:
                self.on_dialog_event("call_transferred", {
                    "call_id": str(call_id),
                    "extension": extension,
                    "reason": reason,
                })

        worker = VoiceAgentWorker(
            tenant_id=self.default_tenant_id,
            call_id=call_id,
            session=session,
            streamer=streamer,
            vad=vad,
            db_engine=self.db_engine,
            on_status_change=on_status_change,
            on_transfer_request=on_transfer,
        )

        dialog = SIPDialog(
            call_id=call_id,
            sip_call_id=sip_call_id,
            caller=caller,
            callee=callee,
            remote_ip=remote_ip,
            remote_sip_port=addr[1],
            remote_rtp_port=remote_rtp_port,
            local_rtp_port=local_rtp_port,
            codec=codec,
            streamer=streamer,
            vad=vad,
            worker=worker,
            state=CallState.RINGING,
            from_header=from_hdr,
            to_header=f"{to_hdr};tag={to_tag}",
            cseq=msg.get_header("CSeq"),
        )
        self.dialogs[sip_call_id] = dialog

        # 4. 200 OK with SDP Answer
        sdp_answer = build_sdp_answer(self.advertised_host, local_rtp_port, codec)
        ok_response = SIPMessage(
            is_response=True,
            status_code=200,
            status_phrase="OK",
            headers={
                "Via": msg.get_header("Via"),
                "From": from_hdr,
                "To": dialog.to_header,
                "Call-ID": sip_call_id,
                "CSeq": msg.get_header("CSeq"),
                "Contact": f"<sip:{callee}@{self.advertised_host}:{self.port}>",
                "Content-Type": "application/sdp",
            },
            body=sdp_answer,
        )
        self._send_sip(ok_response, addr)

        if self.on_dialog_event:
            self.on_dialog_event("call_created", {
                "call_id": str(call_id),
                "caller": caller,
                "callee": callee,
                "status": "ringing",
            })

    async def _handle_ack(self, msg: SIPMessage, addr: tuple[str, int]) -> None:
        sip_call_id = msg.get_header("Call-ID")
        dialog = self.dialogs.get(sip_call_id)
        if not dialog:
            return

        dialog.state = CallState.ACTIVE
        logger.info(f"SIP Call {dialog.call_id} is now ACTIVE! Starting conversational worker.")

        if self.on_dialog_event:
            self.on_dialog_event("call_active", {
                "call_id": str(dialog.call_id),
                "status": "active",
            })

        # Start agent turn worker and play greeting
        asyncio.create_task(dialog.worker.run_loop())
        asyncio.create_task(dialog.worker.play_initial_greeting())

    async def _handle_bye(self, msg: SIPMessage, addr: tuple[str, int]) -> None:
        sip_call_id = msg.get_header("Call-ID")
        dialog = self.dialogs.pop(sip_call_id, None)

        resp = SIPMessage(
            is_response=True,
            status_code=200,
            status_phrase="OK",
            headers={
                "Via": msg.get_header("Via"),
                "From": msg.get_header("From"),
                "To": msg.get_header("To"),
                "Call-ID": sip_call_id,
                "CSeq": msg.get_header("CSeq"),
            },
        )
        self._send_sip(resp, addr)

        if dialog:
            dialog.state = CallState.COMPLETED
            dialog.worker.stop()
            dialog.streamer.close()
            duration = int(time.time() - dialog.start_time)
            logger.info(f"SIP Call {dialog.call_id} terminated with duration {duration}s")

            if self.on_dialog_event:
                self.on_dialog_event("call_ended", {
                    "call_id": str(dialog.call_id),
                    "duration": duration,
                    "status": "completed",
                })

    async def _handle_cancel(self, msg: SIPMessage, addr: tuple[str, int]) -> None:
        sip_call_id = msg.get_header("Call-ID")
        dialog = self.dialogs.pop(sip_call_id, None)

        # 200 OK for CANCEL
        resp = SIPMessage(
            is_response=True,
            status_code=200,
            status_phrase="OK",
            headers={
                "Via": msg.get_header("Via"),
                "From": msg.get_header("From"),
                "To": msg.get_header("To"),
                "Call-ID": sip_call_id,
                "CSeq": msg.get_header("CSeq"),
            },
        )
        self._send_sip(resp, addr)

        if dialog:
            dialog.state = CallState.CANCELLED
            dialog.worker.stop()
            dialog.streamer.close()
            if self.on_dialog_event:
                self.on_dialog_event("call_cancelled", {
                    "call_id": str(dialog.call_id),
                    "status": "cancelled",
                })

    async def _handle_refer(self, msg: SIPMessage, addr: tuple[str, int]) -> None:
        sip_call_id = msg.get_header("Call-ID")
        dialog = self.dialogs.get(sip_call_id)
        refer_to = msg.get_header("Refer-To", "sip:1002@127.0.0.1")

        # 202 Accepted
        resp = SIPMessage(
            is_response=True,
            status_code=202,
            status_phrase="Accepted",
            headers={
                "Via": msg.get_header("Via"),
                "From": msg.get_header("From"),
                "To": msg.get_header("To"),
                "Call-ID": sip_call_id,
                "CSeq": msg.get_header("CSeq"),
            },
        )
        self._send_sip(resp, addr)

        if dialog:
            dialog.state = CallState.TRANSFERRED
            dialog.worker.stop()
            if self.on_dialog_event:
                self.on_dialog_event("call_transferred", {
                    "call_id": str(dialog.call_id),
                    "extension": refer_to,
                    "status": "transferred",
                })

    def _send_sip(self, msg: SIPMessage, addr: tuple[str, int]) -> None:
        if self._transport and not self._transport.is_closing():
            raw = msg.encode()
            self._transport.sendto(raw, addr)

    def stop(self) -> None:
        self.is_running = False
        for dialog in list(self.dialogs.values()):
            dialog.worker.stop()
            dialog.streamer.close()
        self.dialogs.clear()
        if self._transport:
            self._transport.close()
            self._transport = None
