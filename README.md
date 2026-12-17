# TalkPilot

**A real time voice helpline agent for Bangladeshi online shops, for callers who mix Bangla, English and romanized Bangla in one sentence.**
It verifies the caller, looks up orders, changes addresses, cancels orders, starts returns and hands off to a human with a summary. It never acts on what a model guessed: every write is read back and needs an explicit yes.

| | |
|---|---|
| **Type** | Personal project, solo |
| **Made by** | Faiaz Abrar Zaman Pronoy |
| **History** | Built in December 2026: the voice pipeline, Banglish layer, policy and TalkPilotBench on 8 December, the review fixes and the woven interface on 9 December, the TalkPilot name on 10 December, and a fake microphone test, fixes and the helpline robot interface on 11 December |
| **Docs** | [Architecture](docs/architecture.md), [Language layer](docs/language-layer.md), [Latency](docs/latency.md), [Privacy and consent](docs/privacy-and-consent.md), [Benchmark](docs/benchmark.md), [Design decisions](DECISIONS.md) |

![A text call: the caller cancels an order, the agent verifies, reads the order back and waits for a yes; tool calls and latency per turn on the right](docs/img/call-desktop.jpg)

![Recording of a text call: "kore felen" is not taken as a yes, so the agent asks again; "ha" cancels the order](docs/img/demo-cancel.gif)

| | |
|---|---|
| ![The same call in the dark theme](docs/img/call-dark-desktop.jpg) | ![TalkPilotBench: task success with and without the Banglish layer](docs/img/bench-desktop.jpg) |

| | |
|---|---|
| ![Phone: the call controls, AI disclosure and test customers](docs/img/call-phone.jpg) | |

---

## Features

**Calls**
- Microphone calls in the browser, or a text call where you type as the caller or play synthetic caller clips.
- The agent says it is an AI at the start of every call. Audio is never saved; saving the transcript is off by default.
- Barge-in: when the caller talks over the agent, playback stops within 300 ms and the agent knows what was heard.

**Understanding Banglish**
- Numbers said as words in either language ("zero one one double four"), phone numbers, order IDs, money, dates such as "kal" and "porshu", Dhaka addresses and yes or no in all three ways of writing.
- A deterministic layer, so the same words always give the same entities, with or without a model.

**Acting safely**
- A code policy sits between the model and the shop: verify the caller, check they own the order, apply the business rules, read the change back, wait for an explicit yes, then run the tool once.
- Every write first shows as a dry run in the tool panel.
- When the agent cannot help, it hands the call to a human with the intents, actions and what is left.

**No silence**
- Every provider chain ends offline: rule understanding, cached phrases or a tone, or a handoff.
- Spend is capped at 0.05 USD per call and 1 USD per day.

**Console**
- The call as two threads, indigo for the agent and madder for the caller, with each tool call marked in turmeric where it happened.
- Latency per turn on a fixed scale, split into end of turn, speech to text, understanding, tools and first audio.
- Light and dark themes and a phone layout.

## The problem

Facebook commerce shops in Bangladesh answer calls by hand. A typical caller says:

> "Bhai amar order ta cancel korte chai, delivery ajke hobar kotha chilo"
>
> "আমার নাম্বার zero one one double four five five zero two two nine"

Off the shelf voice agents are built for English. They miss "double four", read "kal" as
one day when it can mean yesterday or tomorrow, and a general model will happily call
`cancel_order` before checking who is calling. TalkPilot puts a deterministic Banglish layer
and a code-enforced policy between speech and actions.

## Built with

| Part | Tools |
|---|---|
| Server | Python 3.12, FastAPI, WebSockets through uvicorn, Typer for the command line |
| Speech and understanding | Google Gemini for speech to text, routing and text to speech, or offline rules and placeholder audio |
| Audio | an AudioWorklet in the browser at 16 kHz, energy VAD and a turn detector on the server |
| Shop data | SQLite with synthetic customers and orders |
| Web console | React 18, TypeScript, Vite, lucide icons; Atkinson Hyperlegible, Kalpurush (Bangla, by Tanbin Islam Siyam) and Martian Mono |
| Tests | pytest, pytest-asyncio, Hypothesis, ruff, mypy |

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

## Results

360 synthetic scenarios (clean, messy, interrupted, corrected, ambiguous, adversarial)
across every tool, 28 synthetic caller clips, and a live suite that compares providers.
All numbers come from files in `evidence/bench/`, each stamped with date, commit, machine
and seed. Full tables and caveats: [docs/benchmark.md](docs/benchmark.md).

| Offline, 360 scenarios, rule understander | Task success | Wrong action |
|---|---|---|
| With the Banglish layer | 100.0% | 0.0% |
| Without it (ablation) | 53.6% | 0.0% |

| Live Gemini router, 30 scenarios, 17 Dec run | Task success | Wrong action |
|---|---|---|
| gemini-3.5-flash-lite, with layer | 80.0% | 0.0% (0/30) |
| gemini-3.5-flash-lite, without | 56.7% | 0.0% |
| gemini-3.1-flash-lite, with layer | 66.7% | 0.0% |
| gemini-3.1-flash-lite, without | 63.3% | 0.0% |

| Real time (synthetic clips) | Result |
|---|---|
| End of turn delay | 700 ms (1300 ms when the words look unfinished) |
| Barge-in stop | 300 ms, 0 missed, 0 false interruptions in 80 noise trials |
| STT latency per clip, 3.1 and 3.5-flash-lite | p50 2.3 to 3.7 s (the bottleneck) |
| Caller stops to agent speaks, live | p50 about 7.4 s (9 turns, 17 Dec), too slow for a phone call |
| TTS first audio, 3.8-flash-lite-tts | p50 705 ms |
| Estimated cost per solved call | about 0.0095 USD at list prices |

The first live run (8 Dec) had a 6.7% (2/30) wrong action rate, traced to the model reading
"kore felen" (just do it) as a yes. Writes now need an explicit yes word that the parser
sees (DECISIONS D12). The rerun on 17 Dec after that fix had no wrong action in any of the
120 runs. One run of 30 scenarios per configuration is small: task success moved by up to
20 points between the two runs, so read the gaps between rows as rough.

## Run it

You need **Python 3.12** and, for the first run only, **Node.js 20** to build the console.

- **Windows:** double-click `RUN-TalkPilot.bat`. It creates the Python environment, builds the console when it changed, starts the call server and opens <http://127.0.0.1:8765>.
- **By hand:**

```powershell
py -3.12 -m venv .venv
.venv\Scripts\pip install -e ".[dev]"
cd web; npm install; npm run build; cd ..
.venv\Scripts\talkpilot.exe serve
```

Without a key, TalkPilot runs with the rule understander and placeholder audio. Press **Text call and clips**, then type as the caller (try `amar order ta kothay`) or play a synthetic clip. Test customers with phone numbers and order IDs are listed on the left. With `GEMINI_API_KEY` in `.env`, tick **Use live Gemini voice and understanding** for microphone calls.

| Command | What it does |
|---|---|
| `talkpilot serve` | the call server and console on port 8765 |
| `talkpilot sim` | scripted support calls in the terminal |
| `talkpilot bench --suite offline --seed 42` | TalkPilotBench with the rule understander, results in `evidence/bench/` |
| `talkpilot audio` | generates the synthetic caller clips (needs a key) |

## Settings

All optional, in `.env`.

| Setting | Default | What it does |
|---|---|---|
| `GEMINI_API_KEY` | empty | live speech and understanding; empty means offline rules |
| `TALKPILOT_MODE` | `live` with a key, else `mock` | force `mock` to stay offline with a key set |
| `TALKPILOT_PORT` | `8765` | server port |
| `TALKPILOT_HOST` | `127.0.0.1` | server address |
| `TALKPILOT_DB` | `.talkpilot/shop.db` | the synthetic shop database |
| `TALKPILOT_TODAY` | the bench date | the date "kal" and "porshu" count from |
| `TALKPILOT_ALLOWED_HOSTS` | empty | extra host names, comma separated, a browser may use to reach the console; loopback and `TALKPILOT_HOST` are always allowed |

## Tests

```powershell
.venv\Scripts\python.exe -m pytest -q          # 158 tests
.venv\Scripts\python.exe scripts\dash_check.py
cd web; npm run build                            # type check and build
```

The tests cover the Banglish parsers (with property tests), turn taking and barge-in, the policy and confirmations, the tools and their authorization, the server and the benchmark.

## Project structure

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

## Notes

- All callers in the benchmark are synthetic: text from a simulator and audio from Gemini
  TTS voices. No result here says anything about real speakers, accents or regions.
- The offline suite's rule understander and simulated caller share vocabulary, so its
  100% is an upper bound on the policy, not a language result.
- Gemini is the only live vendor tested, because it is the only key available.
- WebSocket transport, not WebRTC peer connections: fine on broadband, untested on mobile
  data. No telephony (SIP or PSTN) integration.
- Turn taking is energy VAD with a text hint, not a learned end of turn model.
- Tier B (consented real voices) was prepared and then dropped by the owner; no real voice was collected.

---

## Licence

All rights reserved. You may read the code and run it on your own computer; copying, reuse,
hosting or handing it in as your own work needs written permission. See [LICENSE](LICENSE).
Fonts, libraries and APIs by others keep their own terms, listed in [docs/licences.md](docs/licences.md).
