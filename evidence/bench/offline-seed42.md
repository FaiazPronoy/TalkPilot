# TalkPilotBench offline run, seed 42

Date 2026-12-08T19:14:25, commit `608e36796f` (uncommitted changes), Windows-11-10.0.26300-SP0, 8 cores, 11.8 GB RAM, Python 3.12.4.
Providers: {"stt": "replay (transcript of the injected clip)", "llm": "rule NLU", "tts": "mock voice"}. All data is synthetic.

## Text and task suite

| Configuration | Task success | Wrong action | Correct tool | Correct args | Unneeded confirmation | Handoff correct |
|---|---|---|---|---|---|---|
| rule_with_language_layer | 100.0% (360/360) | 0.0% (0/360) | 100.0% (209/209) | 100.0% (209/209) | 0.8% (3/360) | 100.0% (360/360) |
| rule_without_language_layer | 53.6% (193/360) | 0.0% (0/360) | 46.4% (97/209) | 46.4% (97/209) | 12.5% (45/360) | 61.1% (220/360) |

By category (first configuration):

| Category | n | Success | Wrong action |
|---|---|---|---|
| clean | 60 | 100.0% (60/60) | 0.0% (0/60) |
| messy | 60 | 100.0% (60/60) | 0.0% (0/60) |
| interrupted | 60 | 100.0% (60/60) | 0.0% (0/60) |
| corrected | 60 | 100.0% (60/60) | 0.0% (0/60) |
| ambiguous | 60 | 100.0% (60/60) | 0.0% (0/60) |
| adversarial | 60 | 100.0% (60/60) | 0.0% (0/60) |

## Real time suite

Audio: tierA_synthetic_tts, 28 clips.

| Metric | Value |
|---|---|
| End of turn delay (ms) | p50 700.0 / p95 700.0 (n=28) |
| False cut-offs with a 500 ms pause | 0.0% (0/28) |
| Time to first audio, mock providers (ms) | p50 17.15 / p95 26.06 (n=28) |
| Barge-in stop time (ms) | p50 300.0 / p95 300.0 (n=28) |
| Barge-ins missed | 0 |
| False interruptions: cough | 0.0% (0/20) |
| False interruptions: knock | 0.0% (0/20) |
| False interruptions: echo_leak | 0.0% (0/20) |
| False interruptions: background_tv | 0.0% (0/20) |

Stop time = detection window on audio time plus measured server time. Client side audio stop (Web Audio source.stop) is measured in the browser, not here. Time to first audio here uses mock providers, so it is pipeline overhead only.

## Speech (from saved transcripts)

| Provider, condition | Clips | WER | CER | Concept WER | Switch point acc. | Phone | Order ID | Money | Latency |
|---|---|---|---|---|---|---|---|---|---|
| gemini:gemini-3.5-flash-lite | clean | 10 | 0.6 | 0.635 | 0.475 | 0.4839 | 1/1 | 2/2 | 1/1 | p50 10920.1 / p95 15846.03 (n=8) |
| gemini:gemini-3.5-flash-lite | noise_10db | 10 | 0.7115 | 0.7048 | 0.6346 | 0.4167 | 1/2 | 2/2 | 0/1 | p50 3848.65 / p95 8347.93 (n=10) |
| gemini:gemini-3.5-flash-lite | phone_band | 9 | 0.913 | 0.9377 | 0.7826 | 0.4688 | n/a | 1/1 | 0/1 | p50 7460.4 / p95 14769.09 (n=7) |

## COST

```
{
 "note": "Mock providers cost nothing. Live costs are in the live suite."
}
```
