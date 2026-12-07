# Provider decision

Decided 8 Dec 2026. Evidence: `docs/research.md` section 2 to 4 and `evidence/probes/`.

## Constraint

The only API key on this machine is a Gemini key. No account may be created without the owner. So every live provider is a Gemini model, and every other vendor is an adapter slot with no measurement. This is stated in the README and the benchmark.

## Choices

| Stage | Default (no key) | Live primary | Live fallback | Why |
|---|---|---|---|---|
| STT | Replay STT: returns the stored transcript for a known synthetic clip | `gemini-3.5-flash-lite` audio understanding, one request per turn | `gemini-3.1-flash-lite`, then a spoken "please type or repeat" and handoff | Measured correct Bangla script output; per turn requests keep the adapter simple |
| LLM | Rule NLU (`MockLLM`) built on the language layer | `gemini-3.5-flash-lite`, thinking minimal | `gemini-3.1-flash-lite`, then the rule NLU | 1.3 s for a tool call in the probe; 3.5 picked the safe `lookup_order` first |
| TTS | Cached clips for fixed phrases, a soft placeholder tone for the rest | `gemini-3.8-flash-lite-tts` | `gemini-2.5-flash-preview-tts`, then cached phrase clips | Both returned Bangla audio in the probe |

The rule NLU is always the last LLM fallback because it never needs the network.

## Rejected for now

- Gemini Live native audio models: they hide the STT, LLM and TTS stages inside one model, which breaks per stage measurement, tool gating and the transcript audit. Worth a separate experiment.
- `gemini-3.5-flash`: 35 s for one tool call in the probe.
- MMS-TTS Bengali: non commercial licence, needs torch (about 1 GB on a 5 GB drive), and it reads only Bengali script.
- Local Whisper on this CPU: tested in no form yet; listed as future work because a small model on an i5 cannot keep up with live calls, and Bangla accuracy of the small checkpoints is poor in published reports.
