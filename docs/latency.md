# Latency

## Budget for one turn

```
caller stops ----700 ms----> end of turn ---STT---> layer ---LLM---> policy+tool ---TTS first chunk---> agent audio
              (1300 ms if        |                  <1 ms                <10 ms typical
               words look        +-- speculative STT already started at 300 ms of silence
               unfinished)
```

Measured pieces (sources in `evidence/bench/`):

| Piece | How measured | Result |
|---|---|---|
| End of turn delay | offline suite, 28 synthetic clips, audio time | see benchmark.md |
| Barge-in stop | offline suite, detection window plus server time | see benchmark.md |
| Pipeline overhead with mock providers | offline suite | see benchmark.md |
| STT per clip | live suite, per model and condition | see benchmark.md |
| Router (LLM) call | live suite, 30 scenarios | see benchmark.md |
| TTS first chunk | live suite | see benchmark.md |

## Choices that cut latency

- End of turn on audio time, not wall time, so tests are exact and the 700 ms is the real
  wait the caller feels.
- Speculative STT at 300 ms of silence: if the caller stays quiet, the transcript is often
  ready by the time the turn ends. If they speak again it is thrown away.
- Thinking set to minimal on the router (`thinkingLevel: minimal`); the 3.5 model rejects a
  zero budget.
- Replies are templates, so there is no LLM text generation in the critical path; the
  model only picks a function.
- TTS streams over server sent events; the first chunk is played as soon as it arrives.
- A filler line ("একটু ধরুন") plays if understanding takes longer than 0.8 s.

## What is not measured

- Network transport on mobile data (the WebSocket transport has no jitter buffer).
- Client side audio stop time in real browsers across devices; the stop message and
  `source.stop()` path was exercised in the desktop browser only.
