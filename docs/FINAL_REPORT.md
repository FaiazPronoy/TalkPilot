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

1. **Live router re-measured after the consent fix (done 17 Dec 2026).** Wrong action went from
   2/30 to 0/30 for gemini-3.5-flash-lite with the layer, and 0/30 in all four configurations
   (`evidence/bench/live-llm-seed42-after-d12.md`). Task success moved by up to 20 points between
   the two runs, so the size of the language layer's gain is not pinned down.
2. **Live end to end latency measured, and it is too slow (17 Dec 2026).** 9 of 10 turns:
   p50 6.7 s from the end of turn to first agent audio, about 7.4 s with the end of turn
   delay. STT is 5.2 s of it. A streaming STT provider is the next fix.
3. **STT comparison filled in (17 Dec 2026).** All 28 clips in every condition for both
   flash-lite models. The fallback 3.1-flash-lite matched or beat the primary on entities and
   was faster; 28 synthetic clips are not enough to swap them.
4. **Not all audio was generated.** Gemini TTS quota ran out after 28 of the 66 planned clips
   on 8 Dec, and after 47 on 17 Dec (all three TTS models returned HTTP 429 or no audio).
   The six scripted demo clips (d01 to d06) and the cached agent phrases do not exist yet, so
   without a key the agent speaks with a placeholder tone. `talkpilot audio` fills only the
   gaps, so a later run with fresh quota finishes them. The speech benchmark above used the
   first 28 clips; the 19 new ones are not in it yet.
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
| Live task success, 3.5-flash-lite, with layer and without it | 80.0% and 56.7% (17 Dec rerun, 30 scenarios; 80.0% and 76.7% on 8 Dec) |
| Live task success, 3.1-flash-lite, with layer and without it | 66.7% and 63.3% (17 Dec; 53.3% and 36.7% on 8 Dec) |
| Live wrong action, 3.5-flash-lite with layer | 0/30 after the consent fix (2/30 before it) |
| End of turn, barge-in stop | 700 ms, 300 ms, 0 false interruptions in 80 trials |
| STT p50 per clip | 2.8 s (3.1-flash-lite), 3.7 s (3.5-flash-lite), clean |
| Live end to end, caller stops to agent speaks | about 7.4 s p50 (9 turns) |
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
