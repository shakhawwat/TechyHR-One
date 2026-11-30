# Local speech and Groq response pipeline

This prototype runs file-based speech recognition and synthesis locally while using
Groq Cloud for one bounded text response. It does not connect to Brilliant or SIP.
Audio never leaves the host: only the bounded transcript and safety instructions are
sent to Groq. Models load from explicit local paths and raw audio/transcripts are not
persisted by the application.

## Verified host and pinned dependencies

- AMD Ryzen 5 5600G (6 cores / 12 threads), 23 GiB RAM, CPU inference
- Python 3.12; `faster-whisper==1.2.1`, `av==16.0.1`, `piper-tts==1.8.0`
- Groq model `openai/gpt-oss-20b` through the official OpenAI-compatible REST API
- PyAV 19 is incompatible with faster-whisper 1.2.1 (`metadata_errors` was removed),
  so PyAV 16.0.1 is intentionally pinned.

Install exactly the lockfile contents from `services/voice`:

```text
UV_CACHE_DIR=/tmp/techyhr-uv-cache uv sync --frozen
```

## Selected local models and provenance

Models are intentionally excluded from source control under `services/voice/models/`.

| Purpose | Upstream | Installed payload | License / obligations |
|---|---|---:|---|
| English STT | `Systran/faster-whisper-small` | model.bin 483,546,902 bytes | MIT repository/model card; multilingual Whisper small |
| Bangla STT | `sha1779/Faster_BengaliRegionalASR`, revision `1aa680176178448fe6981cab94a77e92d2317e42` | model.bin 483,546,977 bytes | Apache-2.0; Bengali-specific CTranslate2 Whisper small |
| English TTS | `rhasspy/piper-voices`, `en_US-hifi_tts_92-medium` | ONNX 63,221,984 bytes | voice data CC BY 4.0; trained from scratch from Hi-Fi TTS reader 92 |
| Bangla TTS | `rhasspy/piper-voices`, `bn_BD-google-medium` | ONNX 76,782,515 bytes | OpenSLR 37 CC BY-SA 4.0 plus CMU permissive terms; fine-tuned from the CC BY 4.0 English base |
| TTS runtime | `piper-tts==1.8.0` from PyPI | wheel 34.1 MB upstream | GPL-3.0-or-later |

The Piper voices were pinned to repository revision
`04ca88f5685ca5253c701af3687e155b113bd512`. Required attribution, license notices,
and CC BY-SA terms must accompany any distribution or derivative deployment. This
technical verification is not legal approval for production redistribution.

Key SHA-256 values:

```text
3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671  faster-whisper-small/model.bin
2e10da52da79cadfd740971faa500debee63393455a828281a828dfbc8b9ae21  faster-whisper-small-bn/model.bin
14d19c09e5b08c9416ef856fd669118f91813b0772714e3d989adbd70f05ff91  en_US-hifi_tts_92-medium.onnx
825dd8c2315957e0287a14b9744eca1852a688bc369ae33cf8d005b28d9e4ab1  bn_BD-google-medium.onnx
```

## Reproducible model download

These commands are provisioning commands, not application startup behavior:

```text
HF_HOME=/tmp/techyhr-hf-cache .venv/bin/hf download Systran/faster-whisper-small \
  --local-dir models/faster-whisper-small
HF_HOME=/tmp/techyhr-hf-cache .venv/bin/hf download sha1779/Faster_BengaliRegionalASR \
  --revision 1aa680176178448fe6981cab94a77e92d2317e42 \
  --local-dir models/faster-whisper-small-bn
HF_HOME=/tmp/techyhr-hf-cache .venv/bin/hf download rhasspy/piper-voices \
  en/en_US/hifi_tts_92/medium/en_US-hifi_tts_92-medium.onnx \
  en/en_US/hifi_tts_92/medium/en_US-hifi_tts_92-medium.onnx.json \
  bn/bn_BD/google/medium/bn_BD-google-medium.onnx \
  bn/bn_BD/google/medium/bn_BD-google-medium.onnx.json \
  --revision 04ca88f5685ca5253c701af3687e155b113bd512 \
  --local-dir models/piper-voices
```

## Run the verified pipelines

Set credentials privately in the invoking shell or an ignored local environment file.
Never commit or print the key:

```text
export GROQ_ENABLED=true
export GROQ_API_KEY='<newly-rotated-key>'
export GROQ_MODEL='openai/gpt-oss-20b'
export GROQ_TIMEOUT_SECONDS=15
export GROQ_MAX_OUTPUT_TOKENS=96
```

The model allowlist contains only `openai/gpt-oss-20b`. Groq currently documents it as
a production, multilingual model. Environment validation fails closed if Groq is
disabled, the key is absent, the model is unsupported, or limits are invalid.

English:

```text
.venv/bin/python -m voice_service.local_ai.cli --language en \
  --audio input-en.wav --output response-en.wav --consent --timeout 120 \
  --stt-model models/faster-whisper-small \
  --tts-model models/piper-voices/en/en_US/hifi_tts_92/medium/en_US-hifi_tts_92-medium.onnx
```

Bangla:

```text
.venv/bin/python -m voice_service.local_ai.cli --language bn \
  --audio input-bn.wav --output response-bn.wav --consent --timeout 120 \
  --stt-model models/faster-whisper-small-bn \
  --tts-model models/piper-voices/bn/bn_BD/google/medium/bn_BD-google-medium.onnx
```

`--consent` is mandatory. Input is limited to PCM WAV, 30 seconds, and 10 MiB.
Temporary STT files are automatically deleted. The CLI has no local-LLM or fallback
provider selection. Deterministic FAQ behavior is retained only for unit tests and
local handover/sensitive-data refusal paths.

## Historical local speech verification (Step 06B, 2026-11-19)

- English Piper speech: two phrases transcribed exactly; 2.63/1.47 s with the selected
  model (cold/warm).
- Bangla OpenSLR 37 human speech (CC BY-SA 4.0): one phrase exact; one phrase had two
  localized word errors; 3.51/2.87 s with the selected Bengali model.
- Bangla Piper speech: two phrases produced Bengali-script near-reference transcripts
  in 1.93/2.58 s. The generic multilingual model failed this evaluation.
- The former local response-engine benchmarks were 65.925 s English and 71.269 s
  Bangla end to end. That engine is no longer imported, selectable, or used at runtime.
- Instrumented warm English: 2.886 s STT, 13.687 s response, 1.233 s TTS,
  17.806 s total, and an 18.077 s output WAV.
- Instrumented warm Bangla: 3.759 s STT, 56.433 s response, 0.810 s TTS,
  61.002 s total, and a 5.016 s output WAV.
- The two-language benchmark process peaked at 855,068 KiB RSS, excluding the former
  response-engine process.
- Both 22,050 Hz mono output WAVs were accepted and played by local `aplay`.

These are observations on one host, not accuracy or latency guarantees. The evaluation
set is tiny and includes synthetic TTS speech; it is not a production benchmark.

## Tests and boundaries

```text
LOCAL_WHISPER_EN_MODEL_PATH=models/faster-whisper-small \
LOCAL_WHISPER_BN_MODEL_PATH=models/faster-whisper-small-bn \
PIPER_EN_MODEL_PATH=models/piper-voices/en/en_US/hifi_tts_92/medium/en_US-hifi_tts_92-medium.onnx \
PIPER_BN_MODEL_PATH=models/piper-voices/bn/bn_BD/google/medium/bn_BD-google-medium.onnx \
.venv/bin/pytest -q
```

Mocked Groq tests cover English/Bangla, credentials, disabled configuration, model
allowlisting, 401/403/404/429/5xx, timeout, network failure, malformed responses,
length limits, token usage, handover, sensitive-data refusal, and absence of fallback.

Groq free-tier limits vary by account and can return HTTP 429; the adapter makes no
automatic retry and does not activate billing. Cloud inference transmits selected
prompt text to Groq, so confidential records must stay in authenticated systems. HTTP
errors and CLI status output exclude keys and raw transcripts. Token counts returned
by Groq are reported without logging prompt content.

This is a file-based development prototype, not a live telephone service. There is no
microphone capture, streaming/VAD turn-taking, echo cancellation, production RAG,
employee-record access, carrier integration, or automatic human transfer. Cloud model
responses can be incomplete or inaccurate. Human handover remains a deterministic
intent flag for a future adapter.
