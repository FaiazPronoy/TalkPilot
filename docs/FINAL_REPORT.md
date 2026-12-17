# Final report, 8 Dec 2026

Updated 11 Dec 2026. Everything is on `main`, the only branch. Not pushed; the repository has
no remote.

- 9 Dec: review fixes (writes need the order ID, D14) and the redesign.
- 10 Dec: only order IDs the caller said count (D15), browser requests must name a known
  host, and the project took the name TalkPilot.
- 11 Dec: the history was rewritten so the earlier working name appears nowhere (commit IDs
  map in `docs/benchmark.md`). A fresh clone installed, built, served, passed the tests and
  reproduced the offline benchmark exactly (timings aside). A fake microphone call and a
  code review found and fixed four bugs: a repeated handoff sentence, a call that kept
  listening after a handoff, a microphone button offered without live speech to text, and
  `TALKPILOT_MODE=mock` not keeping a keyed server offline.

## Incomplete or blocked

1. **The live router was not re-measured after the consent fix.** The live run measured a 6.7%
   (2/30) wrong action rate for gemini-3.5-flash-lite with the layer. The cause was the model
   reading "kore felen" (just do it) as yes. It is fixed and tested (D12, commit `139d936`).
   The rerun failed because the Gemini key's daily quota was used up (HTTP 429 and 503).
   Command for the rerun:
   `talkpilot bench --suite live --parts llm --limit 30 --pace 3 --out evidence/bench/live-llm-seed42.json`
2. **No live end to end latency.** All 10 turns hit HTTP 429. Composing the measured parts gives
   about 5 s from the caller stopping to the agent speaking. STT, at about 3 s, is the bottleneck.
3. **The STT comparison is thin.** 3.5-flash-lite transcribed 20 to 22 of 28 clips per
   condition. 3.1-flash-lite managed only 5 to 8, and 3.5-flash only 2, because of quota.
4. **Not all audio was generated.** Gemini TTS quota ran out after 28 of the 66 planned clips.
   The six scripted demo clips (d01 to d06) and the cached agent phrases do not exist, so
   without a key the agent speaks with a placeholder tone.
5. **No real microphone call was made.** A fake audio device in headless Chromium ran the
   real capture, socket, turn taking and barge-in path once (`evidence/probes/`): the page
   stopped the agent's audio 281 ms after the caller's speech began. No real microphone,
   speaker, echo or live provider was part of that run.

## What works

- `talkpilot sim`: scripted support calls with no key.
- `talkpilot serve` with the web console:
  - text calls and synthetic clip calls
  - live transcript and agent state
  - tool calls with dry runs
  - latency waterfall and handoff summary
  - mic permission, error, empty and loading states
  - TalkPilotBench dashboard
- Checked at 1440 px and 375 px (`docs/img/`).
- Banglish layer, tested in 3 scripts:
  - numbers, phones (including "double four"), order IDs, money (দেড় হাজার, ek hajar pachsho)
  - relative dates and Dhaka addresses
  - yes, no and acknowledgement, and negation
- The policy:
  - verification and ownership are checked inside each tool
  - a dry run, a read-back, and an explicit yes word come before every write
  - a yes to a read-back the caller cut off does not count
  - idempotent writes
  - handoff with a summary on anger, sensitive topics, repeated failure or provider failure
- Provider chains with automatic fallback and a per call spend gate. Every chain ends in an
  offline link or a handoff, never silence.
- TalkPilotBench with 360 scenarios, ablation, real time suite, live suite, and evidence files.
- Tier B consent form, metadata format, intake and withdrawal tools. Intake refuses to run
  without approval. Nothing has been collected.

## Commands

```
RUN-TalkPilot.bat                                   (Windows, first run sets everything up)
.venv\Scripts\talkpilot serve                       http://127.0.0.1:8765
.venv\Scripts\talkpilot sim
.venv\Scripts\talkpilot bench --suite offline --seed 42
.venv\Scripts\python -m pytest -q
```

## Measured results (details in docs/benchmark.md)

| What | Result |
|---|---|
| Offline task success, with layer and without it | 100.0% and 53.6% (360 scenarios, rule NLU) |
| Offline wrong action | 0/360 in both |
| Live task success, 3.5-flash-lite, with layer and without it | 80.0% and 76.7% (30 scenarios) |
| Live task success, 3.1-flash-lite, with layer and without it | 53.3% and 36.7% |
| Live wrong action, 3.5-flash-lite with layer | 6.7% before the consent fix |
| End of turn, barge-in stop | 700 ms, 300 ms, 0 false interruptions in 80 trials |
| STT p50, 3.5-flash-lite | 2.9 s clean |
| TTS first audio p50 | 705 ms (3.8-flash-lite-tts), 882 ms (3.1-flash-tts-preview) |
| Estimated cost per solved call | about 0.0095 USD at list prices |
| Spent this run | at least 0.21 USD estimated at list prices for the benchmark runs; audio generation was not metered (0 on a free tier key) |

## Definition of done

| Item | Status |
|---|---|
| No-key simulator completes a full support flow | Done |
| Live browser voice call works with keys | Partly: live providers run and a fake microphone ran the browser path; no real mic with live STT |
| Phone, money, date and address parsing tested | Done |
| Barge-in works and its stop time is measured | Done: 300 ms server side over 28 clips; 281 ms in the browser in one fake microphone run |
| Verification and confirmation cannot be bypassed | Done, with hostile model tests |
| Provider failure never leaves silence | Done, tested |
| TalkPilotBench reproduces from one command | Done |
| Ablation shows the layer's true value | Done (offline and live) |
| Wrong action rate reported honestly | Done |
| UI checked with desktop and phone screenshots | Done |
| Tests, ruff, mypy, web build, dash check | Done (158 tests on 11 Dec 2026) |
| No unconsented voice data | Done |
| Pushed only with the owner's approval; nothing deployed | Done (public on GitHub, 17 Dec 2026) |

## Decisions for the owner

1. Push: done on 17 Dec 2026 with the owner's approval, to the public repository github.com/FaiazPronoy/TalkPilot.
2. Licence: settled on 17 Dec 2026, all rights reserved (`LICENSE`), same as the owner's other public projects.
3. Tier B with real speakers: dropped by the owner on 17 Dec 2026. The consent form and tools stay in the repo, unused; no voice was collected.
4. Gemini quota or budget for the live rerun, the missing audio clips and live end to end.
   The alternative is a paid key, or a streaming STT vendor to fix the 3 s STT latency.
