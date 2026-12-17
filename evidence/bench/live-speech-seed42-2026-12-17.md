# TalkPilotBench live run, seed 42

Date 2026-12-17T15:07:38, commit `2c065bc892` (uncommitted changes), Windows-11-10.0.26300-SP0, 8 cores, 11.8 GB RAM, Python 3.12.4.
Providers: {"stt": ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"], "llm": ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"], "tts": ["gemini-3.8-flash-lite-tts", "gemini-3.1-flash-tts-preview"], "parts": ["stt", "e2e"]}. All data is synthetic.

## Speech (from saved transcripts)

| Provider, condition | Clips | WER | CER | Concept WER | Switch point acc. | Phone | Order ID | Money | Latency |
|---|---|---|---|---|---|---|---|---|---|
| gemini:gemini-3.1-flash-lite | clean | 28 | 0.4932 | 0.4571 | 0.449 | 0.6486 | 5/6 | 4/4 | 3/3 | p50 2769.65 / p95 13669.91 (n=28) |
| gemini:gemini-3.1-flash-lite | noise_10db | 28 | 0.5306 | 0.5154 | 0.4558 | 0.5676 | 5/6 | 4/4 | 2/3 | p50 2319.05 / p95 9413.15 (n=28) |
| gemini:gemini-3.1-flash-lite | phone_band | 28 | 0.6395 | 0.6145 | 0.5884 | 0.6216 | 5/6 | 4/4 | 2/3 | p50 2336.35 / p95 9106.09 (n=28) |
| gemini:gemini-3.5-flash | clean | 28 | 0.5372 | 0.5565 | 0.4362 | 0.5541 | 3/4 | 2/2 | 2/2 | p50 33580.6 / p95 46705.71 (n=18) |
| gemini:gemini-3.5-flash-lite | clean | 28 | 0.602 | 0.602 | 0.4966 | 0.5315 | 5/6 | 4/4 | 2/3 | p50 3655.05 / p95 12102.02 (n=28) |
| gemini:gemini-3.5-flash-lite | noise_10db | 28 | 0.5782 | 0.5537 | 0.5204 | 0.5946 | 3/6 | 3/4 | 1/3 | p50 3068.85 / p95 11768.34 (n=28) |
| gemini:gemini-3.5-flash-lite | phone_band | 28 | 0.7483 | 0.7261 | 0.6599 | 0.5315 | 5/6 | 4/4 | 2/3 | p50 2976.3 / p95 13790.45 (n=28) |

## E2E

```
{
 "turns": 10,
 "failures": 1,
 "stt_ms": {
  "n": 9,
  "p50": 5164.3,
  "p90": 5755.8,
  "max": 5892.0
 },
 "llm_ms": {
  "n": 9,
  "p50": 883.6,
  "p90": 4099.2,
  "max": 4121.8
 },
 "tts_first_ms": {
  "n": 9,
  "p50": 681.6,
  "p90": 759.7,
  "max": 762.2
 },
 "total_after_end_of_turn_ms": {
  "n": 9,
  "p50": 6722.5,
  "p90": 10063.8,
  "max": 10277.5
 },
 "note": "Sequential STT, LLM and first TTS chunk after the caller stops. Add the end of turn delay from the real time suite for the full gap."
}
```

## COST

```
{
 "estimated_usd": 0.02847,
 "by_part": {
  "stt": 0.02264,
  "e2e": 0.00584
 },
 "cap_usd": 1.0,
 "cap_reached": false,
 "rates_date": "2026-12-08",
 "note": "Estimate at list prices. A free tier key is billed nothing."
}
```
