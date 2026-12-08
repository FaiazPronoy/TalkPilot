# Architecture

```
 Browser                              Server (FastAPI, one asyncio loop per call)
 ------------------------             ------------------------------------------------------
 getUserMedia (echo cancel)
   -> AudioWorklet 16 kHz ---WS--->  CallSession.push_audio
      20 ms Int16 frames              -> EnergyVAD + TurnDetector (audio time)
                                         | speculate at 300 ms silence -> STT chain (early)
                                         | end of turn at 700 ms (1300 ms if unfinished)
                                      -> STT chain  (Gemini flash-lite x2, then error)
                                      -> language layer: normalize() keeps raw + values
                                      -> DialogueManager
                                           LLM chain proposes  (Gemini x2, then rule NLU)
                                           policy decides: verify, preconditions, read-back,
                                           explicit yes, idempotent tool call
                                           reply = Bangla template filled by tool results
                                      -> TTS chain  (Gemini TTS x2, then cached phrases/tone)
 Web Audio playback  <---WS---------  8 byte header (reply id, seq) + 24 kHz PCM
   playback acks every 100 ms ---->   played_ms: what the caller actually heard
   barge-in: server sends stop  <---  300 ms of caller speech while agent audio plays
```

## Modules

| Path | Job |
|---|---|
| `talkpilot/realtime` | PCM helpers, VAD, turn detector, `CallSession` (states, speculative STT, filler, barge-in, playback tracking), `VirtualCall` driver for tests |
| `talkpilot/language` | Folding, tokenizing, Bangla and English number words, phones, order IDs, money, dates, Dhaka addresses, intent lexicon, speakable forms |
| `talkpilot/dialogue` | State, proposals, the policy (`DialogueManager`), reply templates, handoff summary |
| `talkpilot/tools` | SQLite schema, deterministic seed (Nodi Fashion, 60 customers), `Shop` tools with authorization inside each tool |
| `talkpilot/providers` | Gemini STT, router and streaming TTS; rule NLU; replay STT and mock TTS; fallback chains with a per call spend gate |
| `talkpilot/safety` | Call limits, rate limiter, daily spend meter |
| `talkpilot/observability` | Price table, per turn traces, call store |
| `talkpilot/bench` | Scenarios, simulated caller, metrics, offline and live runners, Tier A audio, Tier B tooling |
| `web/` | React console: call screen and TalkPilotBench dashboard |

## Why the model cannot do damage

1. The model returns one function call. It is turned into a `Proposal`. Nothing runs yet.
2. `DialogueManager` checks the call state: is the caller verified, does the order belong to
   them, is there a pending action, is the caller answering a question.
3. Writes (`update_address`, `cancel_order`, `create_return`) run first as a dry run, which
   checks business rules. The agent reads the exact change back. Only an explicit yes to
   a read-back that was fully heard executes it.
4. Each tool checks authorization again and writes with an idempotency key and a
   conditional update, so a retry cannot apply twice.
5. The spoken reply is a template filled from tool results, so the model cannot state a
   price, a date or a success that the tool did not return.

## Failure paths

Every chain ends in something that needs no network: rule NLU for understanding, cached
phrases or a tone for voice. STT has no offline link; one failure asks the caller to repeat,
two in a row hand the call to a human with a summary. A caller is never left in silence.
The spend gate skips paid links once a call reaches its cap, which falls through the same
paths.
