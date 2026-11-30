import audioop
import time
from typing import Callable


class EnergyVAD:
    """Voice Activity Detector and Turn-Taking Analyzer for streaming telephony audio."""

    def __init__(
        self,
        energy_threshold: int = 400,
        speech_onset_frames: int = 3,
        hangover_seconds: float = 0.8,
        min_speech_seconds: float = 0.4,
        max_turn_seconds: float = 15.0,
        on_turn_complete: Callable[[bytes], None] | None = None,
        on_barge_in: Callable[[], None] | None = None,
    ) -> None:
        self.energy_threshold = energy_threshold
        self.speech_onset_frames = speech_onset_frames
        self.hangover_seconds = hangover_seconds
        self.min_speech_seconds = min_speech_seconds
        self.max_turn_seconds = max_turn_seconds
        self.on_turn_complete = on_turn_complete
        self.on_barge_in = on_barge_in

        self._consecutive_speech_frames = 0
        self._is_speaking = False
        self._ai_is_speaking = False
        self._last_speech_time = 0.0
        self._turn_start_time = 0.0
        self._buffer = bytearray()
        self._pre_buffer = bytearray()
        self._max_pre_buffer_bytes = 16000 * 2 * 1  # 1 second of pre-speech buffer

    def set_ai_speaking(self, speaking: bool) -> None:
        self._ai_is_speaking = speaking

    def check_hangover(self) -> None:
        """Flushes turn if caller stopped sending audio or fell silent."""
        if self._is_speaking and self._last_speech_time > 0:
            now = time.perf_counter()
            silence_duration = now - self._last_speech_time
            total_duration = now - self._turn_start_time
            if silence_duration >= self.hangover_seconds or total_duration >= self.max_turn_seconds:
                if total_duration >= self.min_speech_seconds and len(self._buffer) >= int(16000 * 2 * self.min_speech_seconds):
                    completed_audio = bytes(self._buffer)
                    self._buffer.clear()
                    self._is_speaking = False
                    if self.on_turn_complete:
                        self.on_turn_complete(completed_audio)
                else:
                    self._buffer.clear()
                    self._is_speaking = False

    def process_frame(self, pcm16_16k_chunk: bytes) -> None:
        """Process a chunk of 16kHz 16-bit mono audio (typically 20ms = 640 bytes)."""
        if not pcm16_16k_chunk:
            return

        rms = audioop.rms(pcm16_16k_chunk, 2)
        now = time.perf_counter()

        if rms >= self.energy_threshold:
            self._consecutive_speech_frames += 1
            self._last_speech_time = now

            # Detect speech onset
            if not self._is_speaking and self._consecutive_speech_frames >= self.speech_onset_frames:
                self._is_speaking = True
                self._turn_start_time = now
                # Include pre-speech buffer for clean utterance start
                self._buffer = bytearray(self._pre_buffer)
                self._pre_buffer.clear()

                # If caller starts speaking while AI is speaking: Trigger barge-in interruption!
                if self._ai_is_speaking and self.on_barge_in:
                    self.on_barge_in()

            if self._is_speaking:
                self._buffer.extend(pcm16_16k_chunk)
            else:
                self._pre_buffer.extend(pcm16_16k_chunk)
                if len(self._pre_buffer) > self._max_pre_buffer_bytes:
                    self._pre_buffer = self._pre_buffer[-self._max_pre_buffer_bytes :]
        else:
            self._consecutive_speech_frames = 0

            if self._is_speaking:
                self._buffer.extend(pcm16_16k_chunk)
                silence_duration = now - self._last_speech_time
                total_duration = now - self._turn_start_time

                # Check for turn completion (silence hangover met or max duration exceeded)
                if silence_duration >= self.hangover_seconds or total_duration >= self.max_turn_seconds:
                    if total_duration >= self.min_speech_seconds and len(self._buffer) >= int(16000 * 2 * self.min_speech_seconds):
                        completed_audio = bytes(self._buffer)
                        self._buffer.clear()
                        self._is_speaking = False
                        if self.on_turn_complete:
                            self.on_turn_complete(completed_audio)
                    else:
                        # Too short (noise click), discard
                        self._buffer.clear()
                        self._is_speaking = False
            else:
                self._pre_buffer.extend(pcm16_16k_chunk)
                if len(self._pre_buffer) > self._max_pre_buffer_bytes:
                    self._pre_buffer = self._pre_buffer[-self._max_pre_buffer_bytes :]

    def reset(self) -> None:
        self._is_speaking = False
        self._consecutive_speech_frames = 0
        self._buffer.clear()
        self._pre_buffer.clear()
