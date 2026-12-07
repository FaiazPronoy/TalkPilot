# Competitors and where TalkPilot stands

| Product | What it is | Bangla | Actions | Price seen |
|---|---|---|---|---|
| Vapi | Hosted voice agent platform, bring your own STT, LLM, TTS, phone numbers via Twilio or its own | Only through whichever STT and TTS you plug in; no Bangla tooling | Tool calls via webhooks | about $0.05/min hosting plus providers, $0.08 to $0.13/min all in (third party review) |
| Retell AI | Hosted phone agents | Not documented in what we read | Function calls | $0.07 to $0.31/min, about $0.125/min typical (Retell's own pages) |
| Twilio ConversationRelay and similar | Telephony plus speech glue | Depends on the speech vendor | You build them | Per minute telephony plus speech |
| Pipecat / LiveKit Agents | Open source frameworks | No Bangla turn detection; LiveKit's multilingual detector excludes Bengali | You build them | Free code, pay providers |
| BanglaTalk (research) | Dialect aware Bangla assistant | Yes, ten dialects | None, conversational only | Research code |
| Local F-commerce practice | Human agents on phone and Messenger | Native | Manual | Staff time |

Sources: retellai.com pricing comparison pages, dupple.com/learn/vapi-vs-retell-ai, docs.livekit.io turn detector page, arXiv:2510.06188.

## Where TalkPilot is different

1. The language layer is a first class module with deterministic parsers for Bangla, romanized Bangla and English numbers, money, dates, phone numbers and Dhaka addresses. Platforms leave this to the LLM.
2. Verification, confirmation, idempotency and business rules are enforced inside the tools. A platform agent can be prompted into a refund; TalkPilot's tools refuse regardless of what the model says.
3. TalkPilotBench publishes where it breaks, including the wrong action rate and an ablation of its own language layer.

## Where TalkPilot is not different, or is behind

1. Telephony: TalkPilot runs in a browser. It has no phone number, SIP, or PSTN audio path. Vapi and Retell do this today.
2. Scale and uptime: a single process on a laptop. No load testing beyond a rate limiter.
3. Speech quality: TalkPilot uses third party STT and TTS. It does not train a model; any accuracy gain comes from normalization and dialogue policy, not acoustics.
4. Latency: the providers we could measure return whole clips per request, so time to first audio is seconds, behind streaming stacks built on Deepgram or Cartesia.
5. Real speakers: no human recordings have been collected yet. All audio results are on synthetic speech.
