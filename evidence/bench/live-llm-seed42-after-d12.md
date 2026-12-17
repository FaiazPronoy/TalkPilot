# TalkPilotBench live run, seed 42

Date 2026-12-17T14:42:21, commit `44857dc4ac`, Windows-11-10.0.26300-SP0, 8 cores, 11.8 GB RAM, Python 3.12.4.
Providers: {"stt": ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"], "llm": ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"], "tts": ["gemini-3.8-flash-lite-tts", "gemini-3.1-flash-tts-preview"], "parts": ["llm"]}. All data is synthetic.

## Live understanding (Gemini) on the same scenarios

Scenarios: 30, stratified across categories.

| Configuration | Task success | Wrong action | Correct tool | Handoff correct | LLM failures | LLM p50 ms |
|---|---|---|---|---|---|---|
| gemini-3.5-flash-lite with language layer | 80.0% (24/30) | 0.0% (0/30) | 71.4% (15/21) | 93.3% (28/30) | 4/135 | 786.0 |
| gemini-3.5-flash-lite without language layer | 56.7% (17/30) | 0.0% (0/30) | 61.9% (13/21) | 76.7% (23/30) | 8/150 | 881.6 |
| gemini-3.1-flash-lite with language layer | 66.7% (20/30) | 0.0% (0/30) | 61.9% (13/21) | 90.0% (27/30) | 3/120 | 2787.5 |
| gemini-3.1-flash-lite without language layer | 63.3% (19/30) | 0.0% (0/30) | 61.9% (13/21) | 96.7% (29/30) | 1/145 | 1841.7 |

## COST

```
{
 "estimated_usd": 0.16095,
 "by_part": {
  "llm": 0.16095
 },
 "cap_usd": 1.0,
 "cap_reached": false,
 "rates_date": "2026-12-08",
 "note": "Estimate at list prices. A free tier key is billed nothing."
}
```
