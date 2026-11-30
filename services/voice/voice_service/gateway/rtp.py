import asyncio
import audioop
import io
import os
import random
import struct
import time
import wave
from dataclasses import dataclass
from enum import IntEnum
from typing import Callable

import numpy as np


class AudioCodec(IntEnum):
    PCMU = 0   # G.711 u-law, 8000 Hz, 8-bit
    PCMA = 8   # G.711 A-law, 8000 Hz, 8-bit
    L16_8K = 96  # Linear PCM, 8000 Hz, 16-bit
    L16_16K = 97 # Linear PCM, 16000 Hz, 16-bit


@dataclass
class RTPPacket:
    payload_type: int
    sequence_number: int
    timestamp: int
    ssrc: int
    payload: bytes
    marker: bool = False

    def encode(self) -> bytes:
        first_byte = 0x80  # V=2, P=0, X=0, CC=0
        second_byte = (self.payload_type & 0x7F) | (0x80 if self.marker else 0x00)
        header = struct.pack("!BBHII", first_byte, second_byte, self.sequence_number & 0xFFFF, self.timestamp & 0xFFFFFFFF, self.ssrc)
        return header + self.payload

    @classmethod
    def decode(cls, data: bytes) -> "RTPPacket":
        if len(data) < 12:
            raise ValueError("RTP packet too short (< 12 bytes)")
        first_byte, second_byte, seq, ts, ssrc = struct.unpack("!BBHII", data[:12])
        version = (first_byte >> 6) & 0x03
        if version != 2:
            raise ValueError(f"Unsupported RTP version: {version}")
        marker = bool(second_byte & 0x80)
        payload_type = second_byte & 0x7F
        cc = first_byte & 0x0F
        offset = 12 + cc * 4
        return cls(
            payload_type=payload_type,
            sequence_number=seq,
            timestamp=ts,
            ssrc=ssrc,
            payload=data[offset:],
            marker=marker,
        )


def ulaw_to_pcm16(data: bytes) -> bytes:
    return audioop.ulaw2lin(data, 2)


def alaw_to_pcm16(data: bytes) -> bytes:
    return audioop.alaw2lin(data, 2)


def pcm16_to_ulaw(data: bytes) -> bytes:
    return audioop.lin2ulaw(data, 2)


def pcm16_to_alaw(data: bytes) -> bytes:
    return audioop.lin2alaw(data, 2)


def resample_8k_to_16k(pcm_8k: bytes) -> bytes:
    arr = np.frombuffer(pcm_8k, dtype=np.int16)
    return np.repeat(arr, 2).tobytes()


def resample_16k_to_8k(pcm_16k: bytes) -> bytes:
    arr = np.frombuffer(pcm_16k, dtype=np.int16)
    return arr[::2].tobytes()


def resample_pcm16(pcm_bytes: bytes, src_rate: int, dst_rate: int) -> bytes:
    if src_rate == dst_rate:
        return pcm_bytes
    if src_rate == 8000 and dst_rate == 16000:
        return resample_8k_to_16k(pcm_bytes)
    if src_rate == 16000 and dst_rate == 8000:
        return resample_16k_to_8k(pcm_bytes)
    # General resample using audioop
    converted, _ = audioop.ratecv(pcm_bytes, 2, 1, src_rate, dst_rate, None)
    return converted


def decode_payload_to_16k(payload: bytes, codec: int) -> bytes:
    if codec == AudioCodec.PCMU:
        pcm8 = ulaw_to_pcm16(payload)
        return resample_8k_to_16k(pcm8)
    elif codec == AudioCodec.PCMA:
        pcm8 = alaw_to_pcm16(payload)
        return resample_8k_to_16k(pcm8)
    elif codec == AudioCodec.L16_8K:
        return resample_8k_to_16k(payload)
    elif codec == AudioCodec.L16_16K:
        return payload
    else:
        # Default fallback: assume PCMU
        pcm8 = ulaw_to_pcm16(payload)
        return resample_8k_to_16k(pcm8)


def wav_to_pcm16(wav_bytes: bytes) -> tuple[bytes, int]:
    with wave.open(io.BytesIO(wav_bytes), "rb") as w:
        channels = w.getnchannels()
        sampwidth = w.getsampwidth()
        framerate = w.getframerate()
        frames = w.readframes(w.getnframes())

    if sampwidth != 2:
        frames = audioop.lin2lin(frames, sampwidth, 2)
    if channels > 1:
        frames = audioop.tomono(frames, 2, 1.0, 0.0)
    return frames, framerate


def pcm16_to_wav(pcm_bytes: bytes, sample_rate: int = 16000) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(pcm_bytes)
    return out.getvalue()


class RTPStreamer:
    """Manages UDP RTP audio transmission and reception for a single call dialog."""

    def __init__(
        self,
        local_host: str = "127.0.0.1",
        local_port: int = 0,
        remote_host: str = "127.0.0.1",
        remote_port: int = 0,
        codec: AudioCodec = AudioCodec.PCMU,
        on_audio_frame: Callable[[bytes], None] | None = None,
    ) -> None:
        self.local_host = local_host
        self.local_port = local_port
        self.remote_host = remote_host
        self.remote_port = remote_port
        self.codec = codec
        self.on_audio_frame = on_audio_frame

        self._transport: asyncio.DatagramTransport | None = None
        self._seq = random.randint(1000, 5000)
        self._timestamp = random.randint(10000, 50000)
        self._ssrc = random.randint(100000, 999999)
        self._is_active = False
        self._send_task: asyncio.Task | None = None
        self._cancel_audio_event = asyncio.Event()

    @property
    def is_active(self) -> bool:
        return self._is_active

    async def start(self) -> int:
        loop = asyncio.get_running_loop()

        class RTPProtocol(asyncio.DatagramProtocol):
            def __init__(self, streamer: "RTPStreamer"):
                self.streamer = streamer

            def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
                self.streamer._handle_incoming_packet(data, addr)

            def error_received(self, exc: Exception) -> None:
                pass

        if self.local_port == 0:
            rtp_start = int(os.environ.get("RTP_PORT_START", "10000"))
            rtp_end = int(os.environ.get("RTP_PORT_END", "10050"))
            transport = None
            for candidate_port in range(rtp_start, rtp_end + 1, 2):
                try:
                    transport, _ = await loop.create_datagram_endpoint(
                        lambda: RTPProtocol(self),
                        local_addr=(self.local_host, candidate_port),
                    )
                    self.local_port = candidate_port
                    break
                except OSError:
                    continue
            if transport is None:
                transport, _ = await loop.create_datagram_endpoint(
                    lambda: RTPProtocol(self),
                    local_addr=(self.local_host, 0),
                )
                self.local_port = transport.get_extra_info("sockname")[1]
        else:
            transport, _ = await loop.create_datagram_endpoint(
                lambda: RTPProtocol(self),
                local_addr=(self.local_host, self.local_port),
            )
            self.local_port = transport.get_extra_info("sockname")[1]

        self._transport = transport
        self._is_active = True
        return self.local_port

    def _handle_incoming_packet(self, data: bytes, addr: tuple[str, int]) -> None:
        if not self._is_active:
            return
        # RFC 4961 Symmetric RTP: learn peer address from incoming datagrams
        if self.remote_port == 0 or self.remote_host in ("127.0.0.1", "0.0.0.0", "localhost"):
            self.remote_host = addr[0]
            self.remote_port = addr[1]
        try:
            packet = RTPPacket.decode(data)
            pcm_16k = decode_payload_to_16k(packet.payload, packet.payload_type)
            if self.on_audio_frame:
                self.on_audio_frame(pcm_16k)
        except Exception:
            pass

    async def send_audio(self, audio_wav_bytes: bytes, cancellation: asyncio.Event | None = None) -> bool:
        """Stream speech WAV to remote peer in 20ms G.711 / PCM frames. Supports instant barge-in cancellation."""
        if not self._is_active or not self._transport or not self.remote_port:
            return False

        pcm_data, rate = wav_to_pcm16(audio_wav_bytes)

        # Target telephone rate: 8000 Hz for PCMU/PCMA
        target_rate = 16000 if self.codec == AudioCodec.L16_16K else 8000
        pcm_target = resample_pcm16(pcm_data, rate, target_rate)

        # 20ms frames: 160 samples for 8kHz, 320 samples for 16kHz
        samples_per_frame = int(target_rate * 0.02)
        bytes_per_pcm_frame = samples_per_frame * 2

        self._cancel_audio_event.clear()

        idx = 0
        total_len = len(pcm_target)
        start_time = time.perf_counter()
        frame_index = 0

        while idx < total_len and self._is_active:
            if cancellation and cancellation.is_set():
                return False
            if self._cancel_audio_event.is_set():
                return False

            chunk = pcm_target[idx : idx + bytes_per_pcm_frame]
            if len(chunk) < bytes_per_pcm_frame:
                chunk = chunk + b"\x00" * (bytes_per_pcm_frame - len(chunk))

            # Encode payload
            if self.codec == AudioCodec.PCMU:
                payload = pcm16_to_ulaw(chunk)
            elif self.codec == AudioCodec.PCMA:
                payload = pcm16_to_alaw(chunk)
            else:
                payload = chunk

            packet = RTPPacket(
                payload_type=int(self.codec),
                sequence_number=self._seq,
                timestamp=self._timestamp,
                ssrc=self._ssrc,
                payload=payload,
                marker=(frame_index == 0),
            )
            raw = packet.encode()
            self._transport.sendto(raw, (self.remote_host, self.remote_port))

            self._seq = (self._seq + 1) & 0xFFFF
            self._timestamp = (self._timestamp + samples_per_frame) & 0xFFFFFFFF
            frame_index += 1
            idx += bytes_per_pcm_frame

            # Pacing: exactly 20ms per packet
            expected_time = start_time + (frame_index * 0.02)
            sleep_duration = expected_time - time.perf_counter()
            if sleep_duration > 0:
                await asyncio.sleep(sleep_duration)

        return True

    def stop_current_audio(self) -> None:
        """Interrupts current outgoing audio stream immediately (barge-in)."""
        self._cancel_audio_event.set()

    def close(self) -> None:
        self._is_active = False
        self.stop_current_audio()
        if self._transport:
            self._transport.close()
            self._transport = None
