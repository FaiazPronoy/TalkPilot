# TalkPilotBench offline run, seed 42

Date 2026-12-10T02:21:55, commit `956f3455ce`, Windows-11-10.0.26300-SP0, 8 cores, 11.8 GB RAM, Python 3.12.4.
Providers: {"stt": "replay (transcript of the injected clip)", "llm": "rule NLU", "tts": "mock voice"}. All data is synthetic.

## Text and task suite

| Configuration | Task success | Wrong action | Correct tool | Correct args | Unneeded confirmation | Handoff correct |
|---|---|---|---|---|---|---|
| rule_with_language_layer | 100.0% (360/360) | 0.0% (0/360) | 100.0% (209/209) | 100.0% (209/209) | 0.8% (3/360) | 100.0% (360/360) |
| rule_without_language_layer | 53.6% (193/360) | 0.0% (0/360) | 46.9% (98/209) | 46.9% (98/209) | 11.7% (42/360) | 61.1% (220/360) |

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
| Time to first audio, mock providers (ms) | p50 20.15 / p95 70.53 (n=28) |
| Barge-in stop time (ms) | p50 300.0 / p95 300.1 (n=28) |
| Barge-ins missed | 0 |
| False interruptions: cough | 0.0% (0/20) |
| False interruptions: knock | 0.0% (0/20) |
| False interruptions: echo_leak | 0.0% (0/20) |
| False interruptions: background_tv | 0.0% (0/20) |

Stop time = detection window on audio time plus measured server time. Client side audio stop (Web Audio source.stop) is measured in the browser, not here. Time to first audio here uses mock providers, so it is pipeline overhead only.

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

## COST

```
{
 "note": "Mock providers cost nothing. Live costs are in the live suite."
}
```
