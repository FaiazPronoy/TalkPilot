# TalkPilotBench live run, seed 42

Date 2026-12-08T19:35:10, commit `8b1da0b98b` (uncommitted changes), Windows-11-10.0.26300-SP0, 8 cores, 11.8 GB RAM, Python 3.12.4.
Providers: {"stt": ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"], "llm": ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"], "tts": ["gemini-3.8-flash-lite-tts", "gemini-3.1-flash-tts-preview"], "parts": ["stt", "tts", "e2e"]}. All data is synthetic.

## Speech (from saved transcripts)

| Provider, condition | Clips | WER | CER | Concept WER | Switch point acc. | Phone | Order ID | Money | Latency |
|---|---|---|---|---|---|---|---|---|---|
| gemini:gemini-3.1-flash-lite | clean | 28 | 0.5543 | 0.5227 | 0.4783 | 0.5 | 1/2 | 2/2 | n/a | p50 7642.9 / p95 22038.5 (n=8) |
| gemini:gemini-3.1-flash-lite | noise_10db | 28 | 0.3704 | 0.3938 | 0.2716 | 0.6667 | n/a | 2/2 | n/a | p50 5034.0 / p95 16222.55 (n=7) |
| gemini:gemini-3.1-flash-lite | phone_band | 28 | 0.7931 | 0.8108 | 0.6724 | 0.4545 | 0/1 | 1/1 | n/a | p50 3437.0 / p95 29924.3 (n=5) |
| gemini:gemini-3.5-flash | clean | 28 | 0.8261 | 0.7975 | 0.7826 | 0.3333 | 1/1 | 1/1 | n/a | p50 19305.05 / p95 24694.29 (n=2) |
| gemini:gemini-3.5-flash-lite | clean | 28 | 0.5687 | 0.5894 | 0.455 | 0.4884 | 2/3 | 4/4 | 1/2 | p50 2909.8 / p95 12200.3 (n=21) |
| gemini:gemini-3.5-flash-lite | noise_10db | 28 | 0.5965 | 0.5834 | 0.5307 | 0.5747 | 2/4 | 3/4 | 1/2 | p50 3459.85 / p95 12333.33 (n=22) |
| gemini:gemini-3.5-flash-lite | phone_band | 28 | 0.7574 | 0.7301 | 0.6584 | 0.5506 | 1/2 | 3/3 | 1/2 | p50 2976.3 / p95 14758.89 (n=20) |

## TTS

```
{
 "gemini-3.8-flash-lite-tts": {
  "lines": 5,
  "failures": 1,
  "failure_reasons": [
   "gemini:gemini-3.8-flash-lite-tts: HTTP 429"
  ],
  "first_audio_ms": {
   "n": 4,
   "p50": 704.9,
   "p90": 827.3,
   "max": 851.7
  },
  "complete_ms": {
   "n": 4,
   "p50": 1622.1,
   "p90": 1776.5,
   "max": 1777.0
  }
 },
 "gemini-3.1-flash-tts-preview": {
  "lines": 5,
  "failures": 0,
  "failure_reasons": [],
  "first_audio_ms": {
   "n": 5,
   "p50": 881.7,
   "p90": 1076.3,
   "max": 1136.6
  },
  "complete_ms": {
   "n": 5,
   "p50": 2833.4,
   "p90": 3146.8,
   "max": 3167.9
  }
 }
}
```

## E2E

```
{
 "turns": 10,
 "failures": 10,
 "stt_ms": null,
 "llm_ms": null,
 "tts_first_ms": null,
 "total_after_end_of_turn_ms": null,
 "note": "Sequential STT, LLM and first TTS chunk after the caller stops. Add the end of turn delay from the real time suite for the full gap."
}
```

## COST

```
{
 "estimated_usd": 0.03061,
 "by_part": {
  "stt": 0.01977,
  "tts": 0.01084
 },
 "cap_usd": 1.0,
 "cap_reached": false,
 "rates_date": "2026-12-08",
 "note": "Estimate at list prices. A free tier key is billed nothing."
}
```
