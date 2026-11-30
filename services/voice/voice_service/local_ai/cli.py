import argparse
import asyncio
from pathlib import Path
from uuid import uuid4

from voice_service.domain import ActorKind, CallSession, Consent, Language
from voice_service.local_ai.audio import load_wave_file
from voice_service.local_ai.config import LocalAIConfig
from voice_service.local_ai.pipeline import LocalVoicePipeline
from voice_service.local_ai.response import GroqResponseEngine
from voice_service.local_ai.stt import FasterWhisperSTT
from voice_service.local_ai.tts import PiperLocalTTS


async def run(arguments: argparse.Namespace) -> None:
    if not arguments.consent:
        raise SystemExit("--consent is required for development audio transcription")
    language = Language(arguments.language)
    stt_path = arguments.stt_model
    piper_models = {language.value: arguments.tts_model} if arguments.tts_model else {}
    config = LocalAIConfig.from_env(
        stt_model_path=stt_path,
        stt_allowed_paths=(stt_path,),
        piper_models=piper_models,
        timeout_seconds=arguments.timeout,
    )
    validated = load_wave_file(
        arguments.audio,
        max_bytes=config.max_audio_bytes,
        max_seconds=config.max_audio_seconds,
    )
    pipeline = LocalVoicePipeline(
        stt=FasterWhisperSTT(config),
        ai=GroqResponseEngine(config),
        tts=PiperLocalTTS(config),
        timeout_seconds=config.timeout_seconds,
    )
    session = CallSession(
        tenant_id=uuid4(),
        owner_actor_id="local-development-cli",
        owner_kind=ActorKind.EMPLOYEE,
        language=language,
        consent=Consent(transcription=True),
    )
    result = await pipeline.process(session, validated.frame)
    arguments.output.write_bytes(result.output_audio.data)
    print("status=completed provider=groq")
    print(f"human_handover={str(result.request_handover).lower()}")
    print(
        f"prompt_tokens={result.prompt_tokens} completion_tokens={result.completion_tokens} "
        f"total_tokens={result.total_tokens}"
    )
    print(
        f"output={arguments.output} stt_seconds={result.stt_seconds:.3f} "
        f"ai_seconds={result.response_seconds:.3f} tts_seconds={result.tts_seconds:.3f} "
        f"total_seconds={result.total_seconds:.3f}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Offline TechyHR One audio-file voice prototype")
    parser.add_argument("--language", choices=["en", "bn"], required=True)
    parser.add_argument("--audio", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--stt-model", type=Path, default=Path("models/faster-whisper-small"))
    parser.add_argument("--tts-model", type=Path)
    parser.add_argument("--timeout", type=float, default=15.0)
    parser.add_argument("--consent", action="store_true")
    asyncio.run(run(parser.parse_args()))


if __name__ == "__main__":
    main()
