# Research notes

Retrieved on 8 Dec 2026. Prices and limits change often; every figure below names its source and should be rechecked before a budget is set. Figures marked "measured" come from scripts in `scripts/probes/` with saved output in `evidence/probes/`.

## 1. Real-time frameworks

| Option | Version seen | What it gives | Fit for TalkPilot |
|---|---|---|---|
| Pipecat | v1.8.0 on GitHub releases; `pipecat-ai-small-webrtc-prebuilt` 2.5.0 (22 Apr 2026) | Frame pipeline, many provider plugins, `SmallWebRTCTransport` built on aiortc | Good framework. Its value is mostly in provider plugins; none of the plugins help with Banglish parsing, and the WebRTC extra pulls aiortc, PyAV and OpenCV onto a 5 GB disk. |
| LiveKit Agents | `livekit-agents~=1.5`, turn detector plugin 1.5.9 | Rooms, SFU, semantic turn detector | Multilingual turn detector lists 14 languages including Hindi, not Bengali. Needs a LiveKit server (cloud account or Docker). |
| Browser WebRTC (getUserMedia + audio processing) with a WebSocket media channel | Browser built in | Echo cancellation, noise suppression and auto gain from the browser; 16 kHz PCM frames over a WebSocket | No server dependency, testable in pure Python, runs on this machine. Loses WebRTC's jitter buffer and congestion control, which matters on mobile networks. |

Sources: https://github.com/pipecat-ai/pipecat/releases, https://docs.pipecat.ai/api-reference/server/services/transport/small-webrtc, https://docs.livekit.io/agents/logic/turns/turn-detector.md, https://pypi.org/project/livekit-plugins-turn-detector

## 2. Speech to text with Bangla

| Provider | Bangla | Streaming | Price seen | Source quality |
|---|---|---|---|---|
| Deepgram | `language=bn` documented | Yes | from about $0.0042/min (aggregator) | Official page for language, aggregator for price |
| ElevenLabs Scribe v2 | Bengali page, claims 3.1% WER on FLEURS | Realtime model exists | about $0.39/hr realtime (competitor page) | Vendor claims |
| Soniox | Bengali comparison pages | Yes | see soniox.com/compare/stt/pricing | Vendor benchmark, biased |
| Google Chirp 3 | Not confirmed for bn-BD in what we read | Yes | about $0.016/min (aggregator) | Unconfirmed |
| Gemini audio understanding (`gemini-3.5-flash-lite`) | Measured: correct Bangla script transcript of a synthetic clip | No, per request | Audio input billed per token | Measured with our key |
| Gemini Live transcription (`gemini-3.5-transcribe-live`) | Listed for our key with `bidiGenerateContent` | Yes, WebSocket | Not checked | Listed by the models endpoint |

Only Gemini could be tested: it is the only key on this machine. The others are documented, not measured.

## 3. Text to speech with Bangla

| Provider | Bangla | Notes |
|---|---|---|
| Gemini TTS `gemini-3.8-flash-lite-tts` | Measured: returned 442 KB WAV for a Bangla sentence in 4.3 s | Whole clip per request in our probe |
| Gemini TTS `gemini-2.5-flash-preview-tts` | Measured: returned 24 kHz PCM in 5.5 s | A forum report from earlier in 2026 said Bangla failed with "No audio generated"; it worked for us |
| Meta MMS-TTS `facebook/mms-tts-ben` | VITS, Bengali script only | CC-BY-NC 4.0 (seen on a mirror card), needs torch, lowest MOS (3.66) in the BanglaTalk comparison |
| Azure / Google Cloud TTS | bn-BD neural voices are offered by both clouds | Not measured, no key |

Sources: https://ai.google.dev/gemini-api/docs/pricing, https://docs.cloud.google.com/text-to-speech/docs/gemini-tts, https://discuss.ai.google.dev/t/bug-no-audio-generated-error-when-using-bangla-bengali-in-speech-generation/138122, https://huggingface.co/facebook/mms-tts

## 4. LLMs with tool calling

Measured on 8 Dec 2026 from Dhaka on home broadband, one request each, with a Banglish cancel request and two tools:

| Model | Thinking | Latency | Call returned |
|---|---|---|---|
| gemini-3.5-flash-lite | minimal | 1.29 s | `lookup_order(order_id="KT 10452")` |
| gemini-3.5-flash-lite | default | 2.90 s | `lookup_order` |
| gemini-3.1-flash-lite | minimal | 1.26 s | `cancel_order(order_id="KT 10452")` |
| gemini-3.5-flash | default | 35.3 s | `lookup_order` |
| gemma-4-26b-a4b-it | n/a | 503, high demand | none |

Two lessons shaped the design. First, one model jumped straight to `cancel_order` with no verification and no confirmation, so those rules must live in code. Second, both returned the ID as "KT 10452" with a space, so arguments must be normalized before a tool sees them.

Gemini 2.5 Flash Lite answered 404: "no longer available to new users". Anthropic and OpenAI compatible adapters are planned, but no keys are present, so they are not measured.

Pricing (official page, paid tier, per 1M tokens) for reference: gemini-2.5-flash $0.30 text input, $1.00 audio input, $2.50 output. The 3.x prices were not captured in the snippets we read; cost figures in the benchmark use the rate table in `talkpilot/observability/cost.py`, which states its source and date.

## 5. Bangla speech research

- BanglaTalk (Hasan and Roy Dipta, BanglaLP 2025, arXiv:2510.06188): real-time assistant for ten regional dialects, RTP transport, BRDialect ASR fine-tuned from IndicWav2Vec, VITS TTS (MOS 4.49), average end-to-end delay 4.9 s at 24 kbps. It targets dialects; TalkPilot targets Bangla English code-switching and verified actions. Code: github.com/Jak57/BanglaTalk.
- Bengali-Loop (arXiv:2602.14291, Feb 2026): 158.6 h long-form ASR benchmark from 11 YouTube channels plus a diarization set. Baseline Whisper fine-tune at about 34% WER. Its data is scraped video, so TalkPilot does not use it as training or test audio (rule: no scraped voices). It is cited for context only.
- BnSentMix (arXiv:2408.08964): Bengali English code-mixed text for sentiment. Useful evidence that romanized Bangla spelling varies widely.
- CS-FLEURS (arXiv:2509.14161) and a WILDRE 2026 synthetic Bengali English disfluency corpus: code-switched speech exists mostly as read or synthetic speech, which is also TalkPilot's Tier A limit.

## 6. What this means

1. Nobody we found offers a Bangla semantic turn detector, so TalkPilot uses an acoustic endpointer plus a cheap language hint (an unfinished phone number extends the wait).
2. Bangla STT exists from several vendors, but their quality claims are self-reported; TalkPilotBench measures our own cases.
3. Synthetic TTS audio is easy for STT (our probe was word perfect), so Tier A numbers are an upper bound, not a field estimate.
