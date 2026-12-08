# TalkPilot

A real time voice helpline agent for Bangladeshi online shops, built for callers who mix
Bangla, English and romanized Bangla in one sentence. It verifies callers, looks up orders,
changes addresses, cancels and starts returns, and hands off to a human with a summary.
It never acts on what a model guessed: every write is read back and needs an explicit yes.

> Status: working prototype on synthetic data. No licence yet (see `LICENSE-PENDING.md`).

![Call console](docs/img/call-desktop.jpg)

## The problem

Facebook commerce shops in Bangladesh answer calls by hand. A typical caller says:

> "Bhai amar order ta cancel korte chai, delivery ajke hobar kotha chilo"
>
> "আমার নাম্বার zero one one double four five five zero two two nine"

Off the shelf voice agents are built for English. They miss "double four", read "kal" as
one day when it can mean yesterday or tomorrow, and a general model will happily call
`cancel_order` before checking who is calling. TalkPilot puts a deterministic Banglish layer
and a code-enforced policy between speech and actions.

## How it works

```
 mic -> AudioWorklet 16 kHz -> WebSocket -> VAD + turn detector (audio time, 700/1300 ms)
     -> STT (Gemini, speculative at 300 ms) -> Banglish layer (numbers, phones, IDs,
        money, dates, Dhaka addresses, yes/no) -> router proposes one function
     -> policy decides: verify, ownership, business rules, read-back, explicit yes,
        idempotent tool -> Bangla reply from a template -> streaming TTS -> speaker
 barge-in: 300 ms of caller speech stops playback; the server knows what was heard
 every chain ends offline: rule NLU, cached phrases or tone, or a handoff. Never silence.
```

Details: [architecture](docs/architecture.md), [language layer](docs/language-layer.md),
[latency](docs/latency.md), [privacy and consent](docs/privacy-and-consent.md),
[decisions](DECISIONS.md).

## Quick start, no API key

Windows: double click `Run-TalkPilot.bat`. It creates the Python environment, builds the web
console once and opens http://127.0.0.1:8765.

By hand (Python 3.12, Node 20):

```
py -3.12 -m venv .venv
.venv\Scripts\pip install -e ".[dev]"
cd web && npm install && npm run build && cd ..
.venv\Scripts\talkpilot serve
```

Without a key, TalkPilot runs with the rule understander and a placeholder voice. Use
"Text call and clips": type as the caller, or play the synthetic caller clips. Test
customers with phone numbers and order IDs are listed on the left.

Terminal only:

```
.venv\Scripts\talkpilot sim                         # scripted support calls in the terminal
.venv\Scripts\talkpilot bench --suite offline --seed 42
```

With a Gemini key in `.env` (`GEMINI_API_KEY=...`), tick "Use live Gemini voice and
understanding" for microphone calls. Spend is capped per call and per day.

## TalkPilotBench

360 synthetic scenarios (clean, messy, interrupted, corrected, ambiguous, adversarial)
across every tool, 28 synthetic caller clips, and a live suite that compares providers.
All numbers come from files in `evidence/bench/`, each stamped with date, commit, machine
and seed. Full tables and caveats: [docs/benchmark.md](docs/benchmark.md).

| Offline, 360 scenarios, rule understander | Task success | Wrong action |
|---|---|---|
| With the Banglish layer | 100.0% | 0.0% |
| Without it (ablation) | 53.6% | 0.0% |

| Live Gemini router, 30 scenarios | Task success | Wrong action |
|---|---|---|
| gemini-3.5-flash-lite, with layer | 80.0% | 6.7% (2/30, before the consent fix) |
| gemini-3.5-flash-lite, without | 76.7% | 3.3% |
| gemini-3.1-flash-lite, with layer | 53.3% | 3.3% |
| gemini-3.1-flash-lite, without | 36.7% | 0.0% |

| Real time (synthetic clips) | Result |
|---|---|
| End of turn delay | 700 ms (1300 ms when the words look unfinished) |
| Barge-in stop | 300 ms, 0 missed, 0 false interruptions in 80 noise trials |
| STT latency, 3.5-flash-lite | p50 2.9 s (the bottleneck) |
| TTS first audio, 3.8-flash-lite-tts | p50 705 ms |
| Estimated cost per solved call | about 0.0095 USD at list prices |

The 6.7% wrong action rate was traced to the model reading "kore felen" (just do it) as a
yes. Writes now need an explicit yes word that the parser sees (DECISIONS D12). The live
rerun after this fix is still pending because the key's daily quota ran out.

![TalkPilotBench dashboard](docs/img/bench-desktop.jpg)

## Honest limitations

- All callers in the benchmark are synthetic: text from a simulator and audio from Gemini
  TTS voices. No result here says anything about real speakers, accents or regions.
- The offline suite's rule understander and simulated caller share vocabulary, so its
  100% is an upper bound on the policy, not a language result.
- Gemini is the only live vendor tested, because it is the only key available.
- WebSocket transport, not WebRTC peer connections: fine on broadband, untested on mobile
  data. No telephony (SIP or PSTN) integration.
- Turn taking is energy VAD with a text hint, not a learned end of turn model.
- Tier B (consented real voices) is prepared and not collected.

## Repository

```
talkpilot/realtime   audio, VAD, turn taking, barge-in, call session
talkpilot/language   Banglish normalizer and entity parsers
talkpilot/dialogue   policy, confirmation, handoff
talkpilot/tools      synthetic shop and tools with authorization
talkpilot/providers  Gemini adapters, rule NLU, mocks, fallback chains
talkpilot/safety     limits, rate and spend caps
talkpilot/bench      TalkPilotBench
web/             call console and benchmark dashboard
```
