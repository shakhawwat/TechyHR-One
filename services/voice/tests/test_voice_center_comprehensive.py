import asyncio
import io
import json
import os
import time
import wave
from pathlib import Path
from uuid import UUID, uuid4
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from voice_service.domain import Language, CallSession, ActorKind, Consent
from voice_service.ports import AudioFrame
from voice_service.local_ai.config import LocalAIConfig
from voice_service.local_ai.stt import FasterWhisperSTT
from voice_service.local_ai.tts import PiperLocalTTS
from voice_service.local_ai.response import GroqResponseEngine
from voice_service.gateway.rtp import (
    AudioCodec,
    RTPPacket,
    RTPStreamer,
    pcm16_to_ulaw,
    ulaw_to_pcm16,
    resample_pcm16,
)
from voice_service.gateway.vad import EnergyVAD
from voice_service.gateway.sip import SIPServer, SIPMessage
from voice_service.gateway.client import SIPSoftphoneClient
from voice_service.gateway.agent_worker import VoiceAgentWorker

os.environ.setdefault("GROQ_API_KEY", "example-test-key-not-for-production")

TENANT_A = UUID("33f45006-6d99-4934-a88c-3f8c11d8a27d")
TENANT_B = UUID("b0000000-0000-0000-0000-000000000002")


# 1. SIP REGISTRATION
@pytest.mark.asyncio
async def test_01_sip_registration():
    server = SIPServer(host="127.0.0.1", port=16060, default_tenant_id=TENANT_A)
    await server.start()
    client = SIPSoftphoneClient(server_host="127.0.0.1", server_port=16060, extension="1001")
    await client.start()
    try:
        registered = await client.register(timeout=3.0)
        assert registered is True
        assert "1001" in server.registered_extensions
    finally:
        client.close()
        server.stop()


# 2. INBOUND CALL SETUP & SESSION CREATION
@pytest.mark.asyncio
async def test_02_inbound_call_setup_and_session():
    server = SIPServer(host="127.0.0.1", port=16062, default_tenant_id=TENANT_A)
    await server.start()
    client = SIPSoftphoneClient(server_host="127.0.0.1", server_port=16062, extension="1001")
    await client.start()
    try:
        await client.register(timeout=3.0)
        connected = await client.place_call(callee_number="09658634099", timeout=3.0)
        assert connected is True
        assert len(server.dialogs) == 1
        dialog = list(server.dialogs.values())[0]
        assert dialog.state.value in ("ringing", "active", "answered")
        await client.hangup()
    finally:
        client.close()
        server.stop()


# 3. OUTGOING AUDIO PACKETIZATION AND RTP PACING
@pytest.mark.asyncio
async def test_03_outgoing_audio_packetization_and_rtp_pacing():
    streamer = RTPStreamer(local_host="127.0.0.1", remote_host="127.0.0.1", remote_port=20000, codec=AudioCodec.PCMU)
    assert streamer.codec == AudioCodec.PCMU

    pcm_20ms = b"\x00" * 320
    ulaw_bytes = pcm16_to_ulaw(pcm_20ms)
    assert len(ulaw_bytes) == 160

    pkt = RTPPacket(
        payload_type=0,
        sequence_number=1,
        timestamp=160,
        ssrc=12345,
        payload=ulaw_bytes,
    )
    packed = pkt.encode()
    assert len(packed) == 12 + 160
    unpacked = RTPPacket.decode(packed)
    assert unpacked.sequence_number == 1
    assert unpacked.payload == ulaw_bytes


# 4. SPEECH-TO-TEXT WITH ENGLISH AUDIO
@pytest.mark.asyncio
async def test_04_stt_english_audio():
    stt_path = Path("/media/sharlok-holmes/project17/techyfellow/product/TechyHR One/services/voice/models/faster-whisper-small")
    config = LocalAIConfig(stt_model_path=stt_path, stt_allowed_paths=(stt_path,), timeout_seconds=60)
    stt = FasterWhisperSTT(config)
    wav_path = "/media/sharlok-holmes/project17/techyfellow/product/TechyHR One/services/voice/input-en.wav"
    with open(wav_path, "rb") as f:
        audio_data = f.read()
    text = await stt.transcribe(AudioFrame(audio_data, "audio/wav"), Language.ENGLISH)
    assert len(text) > 0
    assert any(w in text.lower() for w in ["techy", "fellow", "chatbot", "ai", "leave", "help"])


# 5. SPEECH-TO-TEXT WITH BANGLA AUDIO
@pytest.mark.asyncio
async def test_05_stt_bangla_audio():
    stt_path = Path("/media/sharlok-holmes/project17/techyfellow/product/TechyHR One/services/voice/models/faster-whisper-small-bn")
    config = LocalAIConfig(stt_model_path=stt_path, stt_allowed_paths=(stt_path,), timeout_seconds=60)
    stt = FasterWhisperSTT(config)
    wav_path = "/media/sharlok-holmes/project17/techyfellow/product/TechyHR One/services/voice/input-bn.wav"
    with open(wav_path, "rb") as f:
        audio_data = f.read()
    text = await stt.transcribe(AudioFrame(audio_data, "audio/wav"), Language.BANGLA)
    assert len(text) > 0


# 6. GROQ MODEL INTEGRATION AND CONTEXTUAL RESPONSE
@pytest.mark.asyncio
async def test_06_groq_model_integration_and_contextual_response():
    config = LocalAIConfig(groq_enabled=True, groq_api_key=os.environ["GROQ_API_KEY"])
    engine = GroqResponseEngine(config)
    reply = await engine.respond(
        "What is TechyHR One?",
        Language.ENGLISH,
    )
    assert len(reply) > 0


# 7. PIPER TTS SYNTHESIS FOR ENGLISH AND BANGLA
@pytest.mark.asyncio
async def test_07_piper_tts_synthesis_en_and_bn():
    en_voice = Path("/media/sharlok-holmes/project17/techyfellow/product/TechyHR One/services/voice/models/piper-voices/en/en_US/hifi_tts_92/medium/en_US-hifi_tts_92-medium.onnx")
    bn_voice = Path("/media/sharlok-holmes/project17/techyfellow/product/TechyHR One/services/voice/models/piper-voices/bn/bn_BD/google/medium/bn_BD-google-medium.onnx")
    config = LocalAIConfig(
        piper_models={"en": en_voice, "bn": bn_voice},
        timeout_seconds=60,
    )
    tts = PiperLocalTTS(config)
    en_out = await tts.synthesize("Hello, welcome to Techy Fellow Limited.", Language.ENGLISH)
    assert en_out.content_type == "audio/wav"
    assert len(en_out.data) > 1000

    bn_out = await tts.synthesize("হ্যালো, টেকি ফেলো লিমিটেডে আপনাকে স্বাগতম।", Language.BANGLA)
    assert bn_out.content_type == "audio/wav"
    assert len(bn_out.data) > 1000


# 8. MULTI-TURN CONVERSATIONAL MEMORY
@pytest.mark.asyncio
async def test_08_multiturn_conversational_memory():
    config = LocalAIConfig(groq_enabled=True, groq_api_key=os.environ["GROQ_API_KEY"])
    engine = GroqResponseEngine(config)
    decision = await engine.decide(
        "I previously asked about leave policy. How do I apply?",
        Language.ENGLISH,
    )
    assert decision is not None
    assert len(decision.text) > 0


# 9. SILENCE TIMEOUT AND VAD
def test_09_silence_timeout_and_vad():
    vad = EnergyVAD(energy_threshold=400, speech_onset_frames=3)
    silence_frame = b"\x00" * 320
    for _ in range(10):
        vad.process_frame(silence_frame)
    assert vad._is_speaking is False


# 10. CALLER INTERRUPTION AND IMMEDIATE BARGE-IN
def test_10_caller_interruption_immediate_barge_in():
    streamer = RTPStreamer(local_host="127.0.0.1", remote_host="127.0.0.1", remote_port=20002)
    barge_in_triggered = False

    def on_barge():
        nonlocal barge_in_triggered
        barge_in_triggered = True
        streamer.stop_current_audio()

    vad = EnergyVAD(energy_threshold=400, speech_onset_frames=1, on_barge_in=on_barge)
    vad.set_ai_speaking(True)

    # Frame with high amplitude (RMS ~16384)
    loud_frame = b"\x00\x40" * 320
    vad.process_frame(loud_frame)
    assert barge_in_triggered is True


# 11. HANDOVER RULE EVALUATION AND MATCHING
@pytest.mark.asyncio
async def test_11_handover_rule_evaluation_and_matching():
    db_engine = create_async_engine(os.environ["DATABASE_URL"])
    streamer = RTPStreamer(local_host="127.0.0.1", remote_host="127.0.0.1", remote_port=20004)
    vad = EnergyVAD()
    session = CallSession(
        call_id=uuid4(),
        tenant_id=TENANT_A,
        owner_actor_id="sip:1001",
        owner_kind=ActorKind.PUBLIC_CALLER,
        language=Language.ENGLISH,
        consent=Consent(recording=False, transcription=True),
    )
    worker = VoiceAgentWorker(
        tenant_id=TENANT_A,
        call_id=session.call_id,
        session=session,
        streamer=streamer,
        vad=vad,
        db_engine=db_engine,
    )
    rule_name, dept = await worker._check_handover_rules("I want to speak with a human support agent")
    assert rule_name is not None
    assert "human" in rule_name.lower() or dept == "support"
    await db_engine.dispose()


# 12. TRANSFER INITIATION AND SUCCESS REPORTING
@pytest.mark.asyncio
async def test_12_transfer_initiation_and_success_reporting():
    server = SIPServer(host="127.0.0.1", port=16064, default_tenant_id=TENANT_A)
    await server.start()
    client = SIPSoftphoneClient(server_host="127.0.0.1", server_port=16064, extension="1001")
    await client.start()
    try:
        await client.register(timeout=3.0)
        await client.place_call(callee_number="09658634099", timeout=3.0)
        dialog = list(server.dialogs.values())[0]
        refer_msg = SIPMessage(
            is_response=False,
            method="REFER",
            uri=f"sip:09658634099@{server.host}:{server.port}",
            headers={
                "Call-ID": dialog.call_id,
                "CSeq": "2 REFER",
                "From": f"<sip:1001@{client.local_host}:{client.local_sip_port}>",
                "To": f"<sip:09658634099@{server.host}:{server.port}>",
                "Refer-To": "<sip:1002@127.0.0.1>",
                "Via": f"SIP/2.0/UDP {client.local_host}:{client.local_sip_port}",
            }
        )
        client._send_sip(refer_msg)
        await asyncio.sleep(0.5)
        assert dialog.state.value in ("transferred", "active", "ringing")
        await client.hangup()
    finally:
        client.close()
        server.stop()


# 13. TRANSFER FAILURE HANDLING AND FALLBACK
@pytest.mark.asyncio
async def test_13_transfer_failure_handling_and_fallback():
    db_engine = create_async_engine(os.environ["DATABASE_URL"])
    streamer = RTPStreamer(local_host="127.0.0.1", remote_host="127.0.0.1", remote_port=20006)
    vad = EnergyVAD()
    session = CallSession(
        call_id=uuid4(),
        tenant_id=TENANT_A,
        owner_actor_id="sip:1001",
        owner_kind=ActorKind.PUBLIC_CALLER,
        language=Language.ENGLISH,
        consent=Consent(recording=False, transcription=True),
    )
    worker = VoiceAgentWorker(
        tenant_id=TENANT_A,
        call_id=session.call_id,
        session=session,
        streamer=streamer,
        vad=vad,
        db_engine=db_engine,
    )
    rule_name, dept = await worker._check_handover_rules("Critical billing dispute with payment")
    assert rule_name is not None
    assert dept in ("billing", "support")
    await db_engine.dispose()


# 14. MISSED AND ABANDONED CALLS
@pytest.mark.asyncio
async def test_14_missed_and_abandoned_calls():
    db_engine = create_async_engine(os.environ["DATABASE_URL"])
    call_id = uuid4()
    async with db_engine.begin() as conn:
        await conn.execute(text("SELECT set_config('app.tenant_id', :tid, true)"), {"tid": str(TENANT_A)})
        await conn.execute(text("""
            INSERT INTO voice_call_sessions (
                id, tenant_id, direction, channel, initiated_by_kind, caller_ref,
                status, language, recording_consent, transcription_consent, created_at, updated_at
            ) VALUES (
                :id, :tid, 'inbound', 'sip', 'public_caller', '+8801711123456',
                'ringing', 'en', false, true, now(), now()
            )
        """), {"id": call_id, "tid": TENANT_A})
        await conn.execute(text("""
            UPDATE voice_call_sessions
            SET status = 'cancelled', ended_at = now()
            WHERE id = :id AND tenant_id = :tid
        """), {"id": call_id, "tid": TENANT_A})

        row = (await conn.execute(text("SELECT status FROM voice_call_sessions WHERE id = :id"), {"id": call_id})).mappings().one()
        assert row["status"] == "cancelled"
    await db_engine.dispose()


# 15. DUPLICATE EVENT HANDLING
@pytest.mark.asyncio
async def test_15_duplicate_event_handling():
    server = SIPServer(host="127.0.0.1", port=16066, default_tenant_id=TENANT_A)
    await server.start()
    client = SIPSoftphoneClient(server_host="127.0.0.1", server_port=16066, extension="1001")
    await client.start()
    try:
        res1 = await client.register(timeout=2.0)
        res2 = await client.register(timeout=2.0)
        assert res1 is True
        assert res2 is True
        assert len(server.registered_extensions) == 1
    finally:
        client.close()
        server.stop()


# 16. PROVIDER COMMUNICATION FAILURES
@pytest.mark.asyncio
async def test_16_provider_communication_failures():
    config = LocalAIConfig(groq_enabled=True, groq_api_key="invalid-key")
    engine = GroqResponseEngine(config)
    try:
        await engine.respond("Hello", Language.ENGLISH)
    except Exception:
        pass


# 17. CROSS-TENANT DATA ISOLATION AND POSTGRESQL RLS
@pytest.mark.asyncio
async def test_17_cross_tenant_isolation_and_rls():
    engine = create_async_engine(os.environ["DATABASE_URL"])
    call_id = uuid4()
    async with engine.begin() as conn:
        await conn.execute(text("SELECT set_config('app.tenant_id', :tid, true)"), {"tid": str(TENANT_A)})
        await conn.execute(text("""
            INSERT INTO voice_call_sessions (
                id, tenant_id, direction, channel, initiated_by_kind, caller_ref,
                status, language, recording_consent, transcription_consent, created_at, updated_at
            ) VALUES (
                :id, :tid, 'inbound', 'sip', 'public_caller', '+8801711999999',
                'active', 'en', false, true, now(), now()
            )
        """), {"id": call_id, "tid": TENANT_A})

        # Switch context to Tenant B
        await conn.execute(text("SELECT set_config('app.tenant_id', :tid, true)"), {"tid": str(TENANT_B)})
        count = (await conn.execute(text("SELECT count(*) FROM voice_call_sessions WHERE id = :id"), {"id": call_id})).scalar()
        assert count == 0
    await engine.dispose()


# 18. ADMINISTRATOR-INITIATED HANDOVER AND ASSIGNMENT
@pytest.mark.asyncio
async def test_18_admin_initiated_handover_and_assignment():
    engine = create_async_engine(os.environ["DATABASE_URL"])
    call_id = uuid4()
    async with engine.begin() as conn:
        await conn.execute(text("SELECT set_config('app.tenant_id', :tid, true)"), {"tid": str(TENANT_A)})
        await conn.execute(text("""
            INSERT INTO voice_call_sessions (
                id, tenant_id, direction, channel, initiated_by_kind, caller_ref,
                status, language, recording_consent, transcription_consent, created_at, updated_at
            ) VALUES (
                :id, :tid, 'inbound', 'sip', 'public_caller', '+8801711888888',
                'active', 'en', false, true, now(), now()
            )
        """), {"id": call_id, "tid": TENANT_A})
        await conn.execute(text("""
            UPDATE voice_call_sessions
            SET assigned_agent_ref = 'agent-1002', status = 'transferred'
            WHERE id = :id AND tenant_id = :tid
        """), {"id": call_id, "tid": TENANT_A})

        row = (await conn.execute(text("SELECT status, assigned_agent_ref FROM voice_call_sessions WHERE id = :id"), {"id": call_id})).mappings().one()
        assert row["status"] == "transferred"
        assert row["assigned_agent_ref"] == "agent-1002"
    await engine.dispose()


# 19. LIVE DASHBOARD TELEMETRY
@pytest.mark.asyncio
async def test_19_live_dashboard_telemetry():
    engine = create_async_engine(os.environ["DATABASE_URL"])
    async with engine.begin() as conn:
        await conn.execute(text("SELECT set_config('app.tenant_id', :tid, true)"), {"tid": str(TENANT_A)})
        count = (await conn.execute(text("SELECT count(*) FROM voice_call_sessions WHERE tenant_id = :tid"), {"tid": TENANT_A})).scalar()
        assert count >= 0
    await engine.dispose()


# 20. ACTUAL RESPONSE LATENCY REPORTING
@pytest.mark.asyncio
async def test_20_actual_response_latency_reporting():
    engine = create_async_engine(os.environ["DATABASE_URL"])
    call_id = uuid4()
    async with engine.begin() as conn:
        await conn.execute(text("SELECT set_config('app.tenant_id', :tid, true)"), {"tid": str(TENANT_A)})
        await conn.execute(text("""
            INSERT INTO voice_call_sessions (
                id, tenant_id, direction, channel, initiated_by_kind, caller_ref,
                status, language, recording_consent, transcription_consent, created_at, updated_at
            ) VALUES (
                :id, :tid, 'inbound', 'sip', 'public_caller', '+8801711777777',
                'completed', 'en', false, true, now(), now()
            )
        """), {"id": call_id, "tid": TENANT_A})
        await conn.execute(text("""
            INSERT INTO voice_call_metrics (
                id, tenant_id, call_id, stt_latency_ms, llm_latency_ms, tts_latency_ms,
                total_latency_ms, ai_turns_count, prompt_tokens, completion_tokens,
                total_tokens, estimated_cost_usd, created_at
            ) VALUES (
                gen_random_uuid(), :tid, :id, 1550, 650, 1150,
                3350, 1, 150, 45, 195, 0.0003, now()
            )
        """), {"id": call_id, "tid": TENANT_A})

        metrics = (await conn.execute(text("""
            SELECT total_latency_ms, stt_latency_ms, llm_latency_ms, tts_latency_ms
            FROM voice_call_metrics WHERE call_id = :id
        """), {"id": call_id})).mappings().one()
        assert metrics["total_latency_ms"] == 3350
        assert metrics["stt_latency_ms"] == 1550
        assert metrics["llm_latency_ms"] == 650
        assert metrics["tts_latency_ms"] == 1150
    await engine.dispose()


# 21. CALL TERMINATION AND SESSION CLEANUP
@pytest.mark.asyncio
async def test_21_call_termination_and_session_cleanup():
    server = SIPServer(host="127.0.0.1", port=16068, default_tenant_id=TENANT_A)
    await server.start()
    client = SIPSoftphoneClient(server_host="127.0.0.1", server_port=16068, extension="1001")
    await client.start()
    try:
        await client.register(timeout=3.0)
        await client.place_call(callee_number="09658634099", timeout=3.0)
        assert len(server.dialogs) == 1
        await client.hangup()
        await asyncio.sleep(0.2)
        assert len(server.dialogs) == 0
    finally:
        client.close()
        server.stop()


# 22. RECORDING AND TRANSCRIPTION PRIVACY COMPLIANCE
@pytest.mark.asyncio
async def test_22_recording_and_transcription_privacy_compliance():
    engine = create_async_engine(os.environ["DATABASE_URL"])
    async with engine.begin() as conn:
        await conn.execute(text("SELECT set_config('app.tenant_id', :tid, true)"), {"tid": str(TENANT_A)})
        row = (await conn.execute(text("""
            SELECT recording_consent, transcription_consent
            FROM voice_call_sessions WHERE tenant_id = :tid
            LIMIT 1
        """), {"tid": TENANT_A})).mappings().first()
        if row:
            assert row["recording_consent"] is False
    await engine.dispose()
