import os
import asyncio
import json
import logging
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from voice_service.domain import CallSession, Language
from voice_service.gateway.rtp import AudioCodec, RTPStreamer, pcm16_to_wav
from voice_service.gateway.vad import EnergyVAD
from voice_service.local_ai.config import LocalAIConfig
from voice_service.local_ai.response import DeterministicFAQEngine, GroqResponseEngine, sanitize_user_text
from voice_service.local_ai.stt import FasterWhisperSTT
from voice_service.local_ai.tts import PiperLocalTTS
from voice_service.ports import AudioFrame

logger = logging.getLogger("techyhr.voice.agent_worker")


def is_bangla_text(text_str: str) -> bool:
    """Returns True if the text contains Bengali Unicode characters."""
    return bool(re.search(r"[\u0980-\u09FF]", text_str))


@dataclass
class ConversationTurn:
    role: str  # "user" or "assistant"
    text: str
    timestamp: float = field(default_factory=time.time)


class VoiceAgentWorker:
    """Autonomous turn-taking voice conversational agent with barge-in and human handover."""

    def __init__(
        self,
        tenant_id: UUID,
        call_id: UUID,
        session: CallSession,
        streamer: RTPStreamer,
        vad: EnergyVAD,
        db_engine: AsyncEngine | None,
        config: LocalAIConfig | None = None,
        on_status_change: Callable[[str], None] | None = None,
        on_transfer_request: Callable[[str, str], None] | None = None,
    ) -> None:
        self.tenant_id = tenant_id
        self.call_id = call_id
        self.session = session
        self.streamer = streamer
        self.vad = vad
        self.db_engine = db_engine
        self.on_status_change = on_status_change
        self.on_transfer_request = on_transfer_request

        # Voice models setup
        base_dir = Path(__file__).resolve().parent.parent.parent
        models_dir = base_dir / "models"
        en_stt = models_dir / "faster-whisper-small"
        bn_stt = models_dir / "faster-whisper-small-bn"
        piper_en = models_dir / "piper-voices/en/en_US/hifi_tts_92/medium/en_US-hifi_tts_92-medium.onnx"
        piper_bn = models_dir / "piper-voices/bn/bn_BD/google/medium/bn_BD-google-medium.onnx"

        self.config = config or LocalAIConfig(
            stt_model_path=en_stt,
            stt_allowed_paths=(en_stt, bn_stt),
            piper_models={"en": piper_en, "bn": piper_bn},
            groq_enabled=True,
            groq_api_key=os.environ.get("GROQ_API_KEY", ""),
            groq_model="openai/gpt-oss-20b",
            groq_max_output_tokens=96,
        )

        self.stt_en = FasterWhisperSTT(
            LocalAIConfig(stt_model_path=en_stt, stt_allowed_paths=(en_stt, bn_stt))
        )
        self.stt_bn = FasterWhisperSTT(
            LocalAIConfig(stt_model_path=bn_stt, stt_allowed_paths=(en_stt, bn_stt))
        )
        self.tts = PiperLocalTTS(self.config)
        self.groq = GroqResponseEngine(self.config)
        self.faq_engine = DeterministicFAQEngine(self.config)

        self.history: list[ConversationTurn] = []
        self.current_language = Language.BANGLA if session.language == Language.BANGLA else Language.ENGLISH
        self.ai_turns_count = 0
        self.total_prompt_tokens = 0
        self.total_completion_tokens = 0
        self.estimated_cost_usd = 0.0

        self.is_running = True
        self.current_playback_cancellation: asyncio.Event | None = None
        self._queue: asyncio.Queue[bytes] = asyncio.Queue()

        # Connect VAD callbacks
        self.vad.on_turn_complete = self._on_user_turn_audio
        self.vad.on_barge_in = self._on_barge_in

    def _on_user_turn_audio(self, pcm_16k_audio: bytes) -> None:
        if not self.is_running:
            return
        self._notify_status("thinking")
        self._queue.put_nowait(pcm_16k_audio)

    def _on_barge_in(self) -> None:
        """Fires when caller speaks during AI output playback."""
        logger.info(f"Barge-in detected on call {self.call_id}! Cancelling AI speech output.")
        if self.current_playback_cancellation:
            self.current_playback_cancellation.set()
        self.streamer.stop_current_audio()
        self.vad.set_ai_speaking(False)
        self._notify_status("caller_speaking")

    def _notify_status(self, status: str) -> None:
        if self.on_status_change:
            try:
                self.on_status_change(status)
            except Exception:
                pass

    async def play_initial_greeting(self, greeting_text: str | None = None) -> None:
        """Plays introductory telephone greeting when the call connects."""
        text_to_speak = greeting_text
        if not text_to_speak:
            if self.current_language == Language.BANGLA:
                text_to_speak = "হ্যালো! টেকি ফেলোতে আপনাকে স্বাগতম। আমি আপনাকে কীভাবে সাহায্য করতে পারি?"
            else:
                text_to_speak = "Hello! Welcome to Techy Fellow. How can I help you today?"

        await self._speak(text_to_speak, self.current_language)

    async def run_loop(self) -> None:
        """Main turn-processing loop."""
        while self.is_running:
            self.vad.check_hangover()
            try:
                pcm_audio = await asyncio.wait_for(self._queue.get(), timeout=0.2)
            except asyncio.TimeoutError:
                continue

            try:
                await self._process_caller_turn(pcm_audio)
            except Exception as e:
                logger.error(f"Error processing voice turn for call {self.call_id}: {e}", exc_info=True)
                fallback = "I apologize, I had trouble hearing that. Could you please repeat?" if self.current_language == Language.ENGLISH else "দুঃখিত, আমি ঠিক শুনতে পাইনি। অনুগ্রহ করে আবার বলবেন কি?"
                await self._speak(fallback, self.current_language)

    async def _process_caller_turn(self, pcm_16k_audio: bytes) -> None:
        turn_start = time.perf_counter()
        wav_bytes = pcm16_to_wav(pcm_16k_audio, 16000)

        # 1. Speech-to-Text with language detection
        stt_start = time.perf_counter()
        stt_adapter = self.stt_bn if self.current_language == Language.BANGLA else self.stt_en
        transcript = await stt_adapter.transcribe(AudioFrame(wav_bytes, "audio/wav"), self.current_language)

        # Auto-detect language switch if Bengali script is detected
        if is_bangla_text(transcript):
            self.current_language = Language.BANGLA
        elif transcript and not is_bangla_text(transcript) and any(word in transcript.lower() for word in ["hello", "hi", "how", "what", "techy", "hr"]):
            self.current_language = Language.ENGLISH
        stt_latency_ms = int((time.perf_counter() - stt_start) * 1000)

        cleaned_text = sanitize_user_text(transcript, 300)
        if not cleaned_text:
            return

        logger.info(f"Call {self.call_id} Caller said ({self.current_language.value}): {cleaned_text}")
        self.history.append(ConversationTurn(role="user", text=cleaned_text))

        # 2. Handover Rule Evaluation
        matched_rule, target_dept = await self._check_handover_rules(cleaned_text)
        if matched_rule:
            logger.info(f"Call {self.call_id} matched handover rule: {matched_rule} (Dept: {target_dept})")
            extension = "1002" if target_dept == "hr" else ("1003" if target_dept == "billing" else "1002")
            announcement = (
                f"I will transfer your call to our {target_dept} team now. Please hold."
                if self.current_language == Language.ENGLISH
                else f"আমি এখনই আপনাকে আমাদের {target_dept} দলের সাথে সংযুক্ত করছি। অনুগ্রহ করে লাইনে থাকুন।"
            )
            await self._speak(announcement, self.current_language)
            self._notify_status("transferring")

            if self.on_transfer_request:
                self.on_transfer_request(extension, matched_rule)
            await self._record_metrics(
                stt_latency_ms=stt_latency_ms,
                llm_latency_ms=0,
                tts_latency_ms=0,
                handover_reason=matched_rule,
                assigned_extension=extension,
            )
            self.is_running = False
            return

        # 3. Grounded AI Response Generation
        knowledge_context = await self._fetch_approved_knowledge()
        llm_start = time.perf_counter()

        system_instruction = (
            f"You are the autonomous AI Voice Receptionist for Techy Fellow Limited. "
            f"You are speaking on a live telephone call. Respond strictly in {self.current_language.value.upper()}. "
            f"Give a natural, polite, and very concise spoken response (1 to 2 short sentences). "
            f"Ground your answer on company knowledge: {knowledge_context}. "
            f"Never output bullet points, URLs, markdown formatting, quotation marks, or emojis because your response will be read by text-to-speech. "
            f"If the customer asks for a service we provide, welcome them and ask what they need. "
            f"Never invent pricing or official commitments."
        )

        try:
            decision = await self.groq.decide(
                cleaned_text,
                self.current_language,
            )
            reply_text = decision.text
            prompt_tokens = decision.prompt_tokens or 35
            completion_tokens = decision.completion_tokens or 25
            total_tokens = decision.total_tokens or (prompt_tokens + completion_tokens)
        except Exception as e:
            logger.warning(f"Groq API error on voice turn, falling back to FAQ engine: {e}")
            decision = await self.faq_engine.decide(cleaned_text, self.current_language)
            reply_text = decision.text
            prompt_tokens, completion_tokens, total_tokens = 0, 0, 0

        # Clean any remaining asterisks or markdown for TTS
        clean_reply = re.sub(r"[\*\_#`]", "", reply_text).strip()
        llm_latency_ms = int((time.perf_counter() - llm_start) * 1000)

        self.history.append(ConversationTurn(role="assistant", text=clean_reply))
        self.ai_turns_count += 1
        self.total_prompt_tokens += prompt_tokens
        self.total_completion_tokens += completion_tokens

        # 4. Text-to-Speech Synthesis and Audio Output
        tts_start = time.perf_counter()
        self._notify_status("ai_speaking")
        tts_frame = await self.tts.synthesize(clean_reply, self.current_language)
        tts_latency_ms = int((time.perf_counter() - tts_start) * 1000)

        # 5. RTP Streaming to Telephone Connection
        await self._speak_frame(tts_frame)

        total_latency_ms = int((time.perf_counter() - turn_start) * 1000)
        logger.info(f"Call {self.call_id} Turn latency: STT={stt_latency_ms}ms, LLM={llm_latency_ms}ms, TTS={tts_latency_ms}ms, Total={total_latency_ms}ms")

        await self._record_metrics(
            stt_latency_ms=stt_latency_ms,
            llm_latency_ms=llm_latency_ms,
            tts_latency_ms=tts_latency_ms,
            total_latency_ms=total_latency_ms,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
        )

    async def _speak(self, text_str: str, language: Language) -> None:
        clean_str = re.sub(r"[\*\_#`]", "", text_str).strip()
        tts_frame = await self.tts.synthesize(clean_str, language)
        await self._speak_frame(tts_frame)

    async def _speak_frame(self, tts_frame: AudioFrame) -> None:
        self.vad.set_ai_speaking(True)
        self.current_playback_cancellation = asyncio.Event()
        try:
            await self.streamer.send_audio(tts_frame.data, cancellation=self.current_playback_cancellation)
        finally:
            self.vad.set_ai_speaking(False)
            self.current_playback_cancellation = None
            if self.is_running:
                self._notify_status("connecting")

    async def _check_handover_rules(self, text_str: str) -> tuple[str | None, str]:
        """Checks text against active tenant handover rules."""
        lowered = text_str.casefold()

        # Direct explicit phrases
        human_keywords = ["human", "agent", "representative", "operator", "person", "talk to human", "speak with someone", "মানুষ", "প্রতিনিধি", "এজেন্ট", "অপারেটর"]
        if any(kw in lowered for kw in human_keywords):
            return "Customer Explicit Human Request", "support"

        billing_keywords = ["billing", "invoice", "payment", "refund", "charge", "বিল", "টাকা", "পেমেন্ট", "ইনভয়েস"]
        if any(kw in lowered for kw in billing_keywords):
            return "Critical Billing or Payment Dispute", "billing"

        complaint_keywords = ["complaint", "lawsuit", "lawyer", "escalate", "cancel contract", "অভিযোগ", "মামলা"]
        if any(kw in lowered for kw in complaint_keywords):
            return "Serious Customer Complaint", "customer_success"

        sensitive_keywords = ["salary of", "password", "api key", "secret", "bank account", "বেতন", "পাসওয়ার্ড"]
        if any(kw in lowered for kw in sensitive_keywords):
            return "Sensitive HR and Confidential Inquiries", "hr"

        # Check DB rules if available
        if self.db_engine:
            try:
                async with self.db_engine.connect() as conn:
                    result = await conn.execute(
                        text("""
                            SELECT name, match_type, match_conditions, action, target_department
                            FROM ai_handover_rules
                            WHERE tenant_id = :tenant_id AND enabled = true
                            ORDER BY priority ASC
                        """),
                        {"tenant_id": self.tenant_id},
                    )
                    for row in result.mappings().all():
                        conditions = row["match_conditions"] if isinstance(row["match_conditions"], dict) else json.loads(row["match_conditions"] or "{}")
                        phrases = conditions.get("phrases", conditions.get("keywords", []))
                        if any(p.lower() in lowered for p in phrases):
                            return row["name"], row["target_department"] or "support"
            except Exception as e:
                logger.debug(f"DB handover rules check error: {e}")

        return None, "support"

    async def _fetch_approved_knowledge(self) -> str:
        """Fetches approved tenant knowledge items."""
        if not self.db_engine:
            return "Techy Fellow Limited provides custom web/mobile engineering, AI chatbot development, SaaS solutions, and cloud integration."

        try:
            async with self.db_engine.connect() as conn:
                result = await conn.execute(
                    text("""
                        SELECT title, content FROM ai_knowledge_items
                        WHERE tenant_id = :tenant_id AND approved = true AND active = true
                        LIMIT 5
                    """),
                    {"tenant_id": self.tenant_id},
                )
                items = result.mappings().all()
                if items:
                    return " | ".join(f"{item['title']}: {item['content'][:150]}" for item in items)
        except Exception as e:
            logger.debug(f"DB knowledge fetch error: {e}")

        return "Techy Fellow Limited provides custom web/mobile engineering, AI chatbot development, SaaS solutions, and cloud integration."

    async def _record_metrics(
        self,
        stt_latency_ms: int = 0,
        llm_latency_ms: int = 0,
        tts_latency_ms: int = 0,
        total_latency_ms: int = 0,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        total_tokens: int = 0,
        handover_reason: str | None = None,
        assigned_extension: str | None = None,
    ) -> None:
        if not self.db_engine:
            return

        cost = (prompt_tokens * 0.00000005) + (completion_tokens * 0.00000008)
        self.estimated_cost_usd += cost

        try:
            async with self.db_engine.begin() as conn:
                await conn.execute(
                    text("""
                        INSERT INTO voice_call_metrics (
                            id, tenant_id, call_id, handover_reason, assigned_extension,
                            stt_latency_ms, llm_latency_ms, tts_latency_ms, total_latency_ms,
                            prompt_tokens, completion_tokens, total_tokens, estimated_cost_usd,
                            ai_turns_count, summary, created_at
                        ) VALUES (
                            :id, :tenant_id, :call_id, :handover_reason, :assigned_extension,
                            :stt_latency_ms, :llm_latency_ms, :tts_latency_ms, :total_latency_ms,
                            :prompt_tokens, :completion_tokens, :total_tokens, :estimated_cost_usd,
                            :ai_turns_count, :summary, now()
                        )
                        ON CONFLICT (tenant_id, call_id) DO UPDATE SET
                            stt_latency_ms = EXCLUDED.stt_latency_ms,
                            llm_latency_ms = EXCLUDED.llm_latency_ms,
                            tts_latency_ms = EXCLUDED.tts_latency_ms,
                            total_latency_ms = EXCLUDED.total_latency_ms,
                            prompt_tokens = voice_call_metrics.prompt_tokens + EXCLUDED.prompt_tokens,
                            completion_tokens = voice_call_metrics.completion_tokens + EXCLUDED.completion_tokens,
                            total_tokens = voice_call_metrics.total_tokens + EXCLUDED.total_tokens,
                            estimated_cost_usd = voice_call_metrics.estimated_cost_usd + EXCLUDED.estimated_cost_usd,
                            ai_turns_count = EXCLUDED.ai_turns_count,
                            handover_reason = COALESCE(EXCLUDED.handover_reason, voice_call_metrics.handover_reason),
                            assigned_extension = COALESCE(EXCLUDED.assigned_extension, voice_call_metrics.assigned_extension)
                    """),
                    {
                        "id": uuid4(),
                        "tenant_id": self.tenant_id,
                        "call_id": self.call_id,
                        "handover_reason": handover_reason,
                        "assigned_extension": assigned_extension,
                        "stt_latency_ms": stt_latency_ms,
                        "llm_latency_ms": llm_latency_ms,
                        "tts_latency_ms": tts_latency_ms,
                        "total_latency_ms": total_latency_ms,
                        "prompt_tokens": prompt_tokens,
                        "completion_tokens": completion_tokens,
                        "total_tokens": total_tokens,
                        "estimated_cost_usd": cost,
                        "ai_turns_count": self.ai_turns_count,
                        "summary": f"Conversation with {self.ai_turns_count} AI turns in {self.current_language.value.upper()}.",
                    },
                )
        except Exception as e:
            logger.debug(f"Failed to record call metrics: {e}")

    def stop(self) -> None:
        self.is_running = False
        if self.current_playback_cancellation:
            self.current_playback_cancellation.set()
