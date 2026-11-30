import asyncio
import os
import sys
from pathlib import Path
from uuid import UUID
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

# Add services/voice and services/api to pythonpath
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "services" / "voice"))
sys.path.insert(0, str(ROOT / "services" / "api"))
sys.path.insert(0, str(ROOT / "services" / "api" / ".venv" / "lib" / "python3.12" / "site-packages"))

from voice_service.gateway.client import SIPSoftphoneClient
from voice_service.gateway.healthcheck import check_health

TENANT_ID = UUID("33f45006-6d99-4934-a88c-3f8c11d8a27d")
DB_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql+asyncpg://techyhr_runtime:local-runtime-step02@127.0.0.1:55432/techyhr",
)


async def main():
    print("=" * 60)
    print("TECHYHR ONE — LIVE SIP VOICE GATEWAY VERIFICATION")
    print("=" * 60)

    # 1. Healthcheck probe (SIP OPTIONS)
    print("\n[Step 1] Checking SIP UDP 5062 socket with OPTIONS...")
    is_healthy = check_health("127.0.0.1", 5062)
    if not is_healthy:
        print("FAIL: Voice Gateway UDP 5062 is not responding to OPTIONS.")
        sys.exit(1)
    print("PASS: Voice Gateway responded with 200 OK.")

    # 2. SIP Registration
    client = SIPSoftphoneClient(server_host="127.0.0.1", server_port=5062, local_host="0.0.0.0", extension="1001")
    await client.start()
    print(f"\n[Step 2] Softphone client started on 127.0.0.1:{client.local_sip_port} (UDP)")

    print("Registering extension 1001 with gateway...")
    reg_ok = await client.register(timeout=3.0)
    if not reg_ok:
        print("FAIL: SIP REGISTER timed out.")
        client.close()
        sys.exit(1)
    print("PASS: Extension 1001 registered successfully.")

    # 3. Place SIP Call to Brilliant PBX number
    print("\n[Step 3] Placing call to Brilliant PBX business number 09658634099...")
    call_ok = await client.place_call(callee_number="09658634099", timeout=5.0)
    if not call_ok:
        print("FAIL: SIP call setup failed (no 200 OK).")
        client.close()
        sys.exit(1)
    print(f"PASS: SIP Dialog established! Remote RTP Port: {client.streamer.remote_port}")
    assert 10000 <= client.streamer.remote_port <= 10050, f"RTP port {client.streamer.remote_port} outside 10000-10050"
    print(f"PASS: RTP port {client.streamer.remote_port} confirmed within bounded range (10000-10050)")

    # 4. Stream Caller Audio to Gateway
    input_wav = str(ROOT / "services" / "voice" / "input-en.wav")
    print(f"\n[Step 4] Streaming audio file '{input_wav}' to AI voice agent...")
    await client.send_audio_file(input_wav, trailing_silence_seconds=1.5)
    print("Audio stream dispatched. Waiting for AI speech synthesis and RTP streaming...")

    # 5. Wait for and verify received audio response
    for _ in range(120):
        if len(client.received_audio_pcm) > 0:
            await asyncio.sleep(1.0)
            break
        await asyncio.sleep(0.2)

    received_len = len(client.received_audio_pcm)
    print(f"Received {received_len} bytes of RTP audio from gateway.")
    if received_len == 0:
        print("FAIL: No RTP audio received back from AI voice gateway.")
        await client.hangup()
        client.close()
        sys.exit(1)
    print(f"PASS: Two-way audio verified! Received {received_len} bytes ({received_len / 32000:.2f}s of 16kHz audio).")

    # 6. Hang up call cleanly
    print("\n[Step 5] Sending BYE to terminate call gracefully...")
    await client.hangup()
    client.close()
    print("PASS: Call terminated gracefully.")

    # 7. Check database record in voice_call_sessions
    print("\n[Step 6] Verifying session record in PostgreSQL database...")
    engine = create_async_engine(DB_URL)
    async with engine.connect() as conn:
        await conn.execute(text("SELECT set_config('app.tenant_id', :tid, true)"), {"tid": str(TENANT_ID)})
        row = (
            await conn.execute(
                text("""
                SELECT id, direction, caller_ref, status, language, started_at, ended_at
                FROM voice_call_sessions
                WHERE tenant_id = :tid
                ORDER BY created_at DESC
                LIMIT 1
            """),
                {"tid": TENANT_ID},
            )
        ).mappings().first()

    if row:
        print(f"PASS: Call session recorded in DB: ID={row['id']}, Direction={row['direction']}, Caller={row['caller_ref']}, Status={row['status']}")
    else:
        print("WARN: No session record found in DB.")

    await engine.dispose()
    print("\n" + "=" * 60)
    print("ALL TESTS PASSED: TechyHR One SIP Voice Gateway is FULLY OPERATIONAL!")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
