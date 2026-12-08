# TalkPilotBench live run, seed 42

Date 2026-12-08T14:42:01, commit `9e8cd604a0` (uncommitted changes), Windows-11-10.0.26300-SP0, 8 cores, 11.8 GB RAM, Python 3.12.4.
Providers: {"stt": ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"], "llm": ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"], "tts": ["gemini-3.8-flash-lite-tts", "gemini-3.1-flash-tts-preview"], "parts": ["llm"]}. All data is synthetic.

## Live understanding (Gemini) on the same scenarios

Scenarios: 30, stratified across categories.

| Configuration | Task success | Wrong action | Correct tool | Handoff correct | LLM failures | LLM p50 ms |
|---|---|---|---|---|---|---|
| gemini-3.5-flash-lite with language layer | 80.0% (24/30) | 6.7% (2/30) | 81.0% (17/21) | 100.0% (30/30) | 0/139 | 812.7 |
| gemini-3.5-flash-lite without language layer | 76.7% (23/30) | 3.3% (1/30) | 76.2% (16/21) | 86.7% (26/30) | 1/170 | 812.2 |
| gemini-3.1-flash-lite with language layer | 53.3% (16/30) | 3.3% (1/30) | 61.9% (13/21) | 73.3% (22/30) | 10/108 | 1177.8 |
| gemini-3.1-flash-lite without language layer | 36.7% (11/30) | 0.0% (0/30) | 33.3% (7/21) | 50.0% (15/30) | 18/103 | 1069.2 |

## COST

```
{
 "estimated_usd": 0.14756,
 "by_part": {
  "llm": 0.14756
 },
 "cap_usd": 1.0,
 "cap_reached": false,
 "rates_date": "2026-12-08",
 "note": "Estimate at list prices. A free tier key is billed nothing."
}
```
