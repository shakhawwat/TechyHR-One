import asyncio
import io
import logging
import random
import re
import struct
import time
import uuid
import wave
from typing import Callable

from voice_service.gateway.rtp import AudioCodec, RTPPacket, RTPStreamer, wav_to_pcm16
from voice_service.gateway.sip import SIPMessage, build_sdp_answer, parse_sdp_audio

logger = logging.getLogger("techyhr.voice.softphone_client")


class SIPSoftphoneClient:
    """SIP softphone client simulator for automated telephony testing and softphone calls."""

    def __init__(
        self,
        server_host: str = "127.0.0.1",
        server_port: int = 5062,
        local_host: str = "127.0.0.1",
        local_sip_port: int = 0,
        extension: str = "1001",
    ) -> None:
        self.server_host = server_host
        self.server_port = server_port
        self.local_host = local_host
        self.local_sip_port = local_sip_port
        self.extension = extension

        self._transport: asyncio.DatagramTransport | None = None
        self.current_call_id: str | None = None
        self.streamer: RTPStreamer | None = None
        self.received_audio_pcm = bytearray()
        self.call_connected_event = asyncio.Event()
        self.call_ended_event = asyncio.Event()
        self.transfer_received_event = asyncio.Event()
        self.transfer_target: str | None = None
        self._responses: dict[int, asyncio.Event] = {}
        self._last_response: SIPMessage | None = None
        self.is_running = False

    async def start(self) -> int:
        loop = asyncio.get_running_loop()

        class ClientProtocol(asyncio.DatagramProtocol):
            def __init__(self, client: "SIPSoftphoneClient"):
                self.client = client

            def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
                asyncio.create_task(self.client._handle_response(data, addr))

            def error_received(self, exc: Exception) -> None:
                pass

        transport, _ = await loop.create_datagram_endpoint(
            lambda: ClientProtocol(self),
            local_addr=(self.local_host, self.local_sip_port),
        )
        self._transport = transport
        self.local_sip_port = transport.get_extra_info("sockname")[1]
        self.is_running = True
        return self.local_sip_port

    async def _handle_response(self, data: bytes, addr: tuple[str, int]) -> None:
        msg = SIPMessage.decode(data)
        self._last_response = msg

        if msg.is_response:
            code = msg.status_code
            if code in self._responses:
                self._responses[code].set()

            if code == 200 and msg.get_header("CSeq", "").endswith("INVITE"):
                # Call answered! Parse SDP answer
                remote_ip, remote_rtp_port, pts = parse_sdp_audio(msg.body)
                if self.streamer:
                    self.streamer.remote_host = remote_ip
                    self.streamer.remote_port = remote_rtp_port

                # Send ACK
                ack = SIPMessage(
                    is_response=False,
                    method="ACK",
                    uri=f"sip:{self.server_host}:{self.server_port}",
                    headers={
                        "Via": f"SIP/2.0/UDP {self.local_host}:{self.local_sip_port};branch=z9hG4bK{random_id()}",
                        "From": msg.get_header("From"),
                        "To": msg.get_header("To"),
                        "Call-ID": msg.get_header("Call-ID"),
                        "CSeq": "1 ACK",
                    },
                )
                self._send_sip(ack)
                self.call_connected_event.set()
        else:
            if msg.method == "BYE":
                # Server hung up
                resp = SIPMessage(
                    is_response=True,
                    status_code=200,
                    status_phrase="OK",
                    headers={
                        "Via": msg.get_header("Via"),
                        "From": msg.get_header("From"),
                        "To": msg.get_header("To"),
                        "Call-ID": msg.get_header("Call-ID"),
                        "CSeq": msg.get_header("CSeq"),
                    },
                )
                self._send_sip(resp)
                self.call_ended_event.set()
            elif msg.method == "REFER":
                self.transfer_target = msg.get_header("Refer-To")
                resp = SIPMessage(
                    is_response=True,
                    status_code=202,
                    status_phrase="Accepted",
                    headers={
                        "Via": msg.get_header("Via"),
                        "From": msg.get_header("From"),
                        "To": msg.get_header("To"),
                        "Call-ID": msg.get_header("Call-ID"),
                        "CSeq": msg.get_header("CSeq"),
                    },
                )
                self._send_sip(resp)
                self.transfer_received_event.set()

    def _send_sip(self, msg: SIPMessage) -> None:
        if self._transport:
            self._transport.sendto(msg.encode(), (self.server_host, self.server_port))

    async def register(self, timeout: float = 3.0) -> bool:
        """Sends SIP REGISTER to gateway."""
        call_id = f"reg-{random_id()}"
        event_200 = asyncio.Event()
        self._responses[200] = event_200

        req = SIPMessage(
            is_response=False,
            method="REGISTER",
            uri=f"sip:{self.server_host}:{self.server_port}",
            headers={
                "Via": f"SIP/2.0/UDP {self.local_host}:{self.local_sip_port};branch=z9hG4bK{random_id()}",
                "From": f"<sip:{self.extension}@{self.server_host}>;tag={random_id()}",
                "To": f"<sip:{self.extension}@{self.server_host}>",
                "Call-ID": call_id,
                "CSeq": "1 REGISTER",
                "Contact": f"<sip:{self.extension}@{self.local_host}:{self.local_sip_port}>",
                "Expires": "3600",
            },
        )
        self._send_sip(req)
        try:
            await asyncio.wait_for(event_200.wait(), timeout=timeout)
            return True
        except asyncio.TimeoutError:
            return False

    async def place_call(
        self,
        callee_number: str = "09658634099",
        codec: AudioCodec = AudioCodec.PCMU,
        timeout: float = 5.0,
    ) -> bool:
        """Places a call to the PBX number or extension."""
        self.current_call_id = f"call-{random_id()}"
        self.received_audio_pcm.clear()
        self.call_connected_event.clear()
        self.call_ended_event.clear()
        self.transfer_received_event.clear()

        # Start RTP receiver streamer
        self.streamer = RTPStreamer(
            local_host=self.local_host,
            local_port=0,
            remote_host=self.server_host,
            remote_port=0,
            codec=codec,
            on_audio_frame=lambda pcm: self.received_audio_pcm.extend(pcm),
        )
        local_rtp_port = await self.streamer.start()

        event_200 = asyncio.Event()
        self._responses[200] = event_200

        sdp_offer = build_sdp_answer(self.local_host, local_rtp_port, codec)
        from_tag = random_id()

        invite = SIPMessage(
            is_response=False,
            method="INVITE",
            uri=f"sip:{callee_number}@{self.server_host}:{self.server_port}",
            headers={
                "Via": f"SIP/2.0/UDP {self.local_host}:{self.local_sip_port};branch=z9hG4bK{random_id()}",
                "From": f"<sip:{self.extension}@{self.server_host}>;tag={from_tag}",
                "To": f"<sip:{callee_number}@{self.server_host}>",
                "Call-ID": self.current_call_id,
                "CSeq": "1 INVITE",
                "Contact": f"<sip:{self.extension}@{self.local_host}:{self.local_sip_port}>",
                "Content-Type": "application/sdp",
            },
            body=sdp_offer,
        )
        self._send_sip(invite)

        try:
            await asyncio.wait_for(self.call_connected_event.wait(), timeout=timeout)
            return True
        except asyncio.TimeoutError:
            return False

    async def send_audio_file(self, wav_path: str, trailing_silence_seconds: float = 1.0) -> bool:
        """Streams WAV file audio to the call with trailing silence for turn completion."""
        if not self.streamer:
            return False
        with open(wav_path, "rb") as f:
            wav_bytes = f.read()
        res = await self.streamer.send_audio(wav_bytes)
        if trailing_silence_seconds > 0:
            silence_wav = io.BytesIO()
            with wave.open(silence_wav, "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(8000)
                w.writeframes(b"\x00\x00" * int(8000 * trailing_silence_seconds))
            await self.streamer.send_audio(silence_wav.getvalue())
        return res

    async def hangup(self) -> None:
        """Sends BYE to end the call."""
        if not self.current_call_id:
            return
        bye = SIPMessage(
            is_response=False,
            method="BYE",
            uri=f"sip:{self.server_host}:{self.server_port}",
            headers={
                "Via": f"SIP/2.0/UDP {self.local_host}:{self.local_sip_port};branch=z9hG4bK{random_id()}",
                "From": f"<sip:{self.extension}@{self.server_host}>",
                "To": f"<sip:pbx@{self.server_host}>",
                "Call-ID": self.current_call_id,
                "CSeq": "2 BYE",
            },
        )
        self._send_sip(bye)
        if self.streamer:
            self.streamer.close()
            self.streamer = None

    def close(self) -> None:
        self.is_running = False
        if self.streamer:
            self.streamer.close()
            self.streamer = None
        if self._transport:
            self._transport.close()
            self._transport = None


def random_id() -> str:
    return uuid.uuid4().hex[:10]
