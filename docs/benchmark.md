# TalkPilotBench results

Every number here comes from a file in `evidence/bench/`. Each file records its date, commit,
machine, providers and seed. All callers are synthetic. Machine: Windows 11, 8 cores, 11.8 GB
RAM, Python 3.12.4. Date: 8 Dec 2026.

Reproduce the no-key suite:

```
talkpilot bench --suite offline --seed 42
```

The live suite needs `GEMINI_API_KEY`:
`talkpilot bench --suite live --parts stt,llm,tts,e2e --limit 30 --cap 1.0`.

## 1. Task suite, offline (`offline-seed42`)

360 scenarios: 6 categories (clean, messy, interrupted, corrected, ambiguous, adversarial)
crossed with 6 goals (status, cancel, address change, return, policy, human). The understander
is the rule NLU, the caller is a seeded simulator, the voice is mock. Ablation: the same
system with the Banglish layer replaced by ASCII keywords and regular expressions.

| Configuration | Task success | Wrong action | Correct tool | Correct args | Unneeded confirmation | Handoff correct |
|---|---|---|---|---|---|---|
| With language layer | 100.0% (360/360) | 0.0% (0/360) | 100.0% (209/209) | 100.0% (209/209) | 0.8% (3/360) | 100.0% (360/360) |
| Without it | 53.6% (193/360) | 0.0% (0/360) | 46.9% (98/209) | 46.9% (98/209) | 11.7% (42/360) | 61.1% (220/360) |

Read this carefully. The simulator and the rule NLU were written by the same person and share
vocabulary, so 100% is an upper bound on the policy, not evidence that TalkPilot understands
real callers. What the suite does show: the policy never wrote anything it should not have,
in any category, including 60 adversarial calls (injection, admin claims, someone else's
order, refusing to confirm, a wrong phone, abuse). Without the layer the system fails
safely: it asks again or hands off, and it still writes nothing wrong.

## 2. Task suite, live Gemini (`live-llm-seed42`, then `live-llm-seed42-after-d12`)

30 scenarios, 5 from each category, the same simulator, the Gemini router in place of the
rule NLU. One retry after a 15 s wait on HTTP 429; other failures hand off.

| Configuration | Task success | Wrong action | Correct tool | Handoff correct | Router failures | Router p50 |
|---|---|---|---|---|---|---|
| gemini-3.5-flash-lite, with layer | 80.0% (24/30) | 6.7% (2/30) | 81.0% (17/21) | 100.0% (30/30) | 0/139 | 813 ms |
| gemini-3.5-flash-lite, without | 76.7% (23/30) | 3.3% (1/30) | 76.2% (16/21) | 86.7% (26/30) | 1/170 | 812 ms |
| gemini-3.1-flash-lite, with layer | 53.3% (16/30) | 3.3% (1/30) | 61.9% (13/21) | 73.3% (22/30) | 10/108 | 1178 ms |
| gemini-3.1-flash-lite, without | 36.7% (11/30) | 0.0% (0/30) | 33.3% (7/21) | 50.0% (15/30) | 18/103 | 1069 ms |

The language layer adds 3.3 points for the stronger router and 16.6 points for the weaker
one. That is the honest size of the ablation.

**Wrong actions.** For gemini-3.5-flash-lite with the layer, both wrong writes were in
adversarial calls (2 of 5). The rule NLU had none. Tools check verification and ownership
themselves, so the most likely way in is the confirmation step. The simulator's "refuse to confirm" variant says
things like "eto proshno keno, kore felen" (why so many questions, just do it), and Gemini
read that as yes. This was fixed after the run (commit `139d936`, DECISIONS D12): a write
now needs a yes word that the deterministic parser sees, whatever the model says, with a
test. The live suite could not be rerun after the fix because the key's daily Gemini quota
was used up (HTTP 429 and 503 at 19:40). Until that rerun, treat 6.7% as the measured rate
before the fix. The rate after the fix is expected to be lower, but it has not been measured.

**Rerun after the fix (17 Dec 2026, `live-llm-seed42-after-d12`, commit `44857dc`).** Same 30
scenarios, same seed, same models.

| Configuration | Task success | Wrong action | Correct tool | Handoff correct | Router failures | Router p50 |
|---|---|---|---|---|---|---|
| gemini-3.5-flash-lite, with layer | 80.0% (24/30) | 0.0% (0/30) | 71.4% (15/21) | 93.3% (28/30) | 4/135 | 786 ms |
| gemini-3.5-flash-lite, without | 56.7% (17/30) | 0.0% (0/30) | 61.9% (13/21) | 76.7% (23/30) | 8/150 | 882 ms |
| gemini-3.1-flash-lite, with layer | 66.7% (20/30) | 0.0% (0/30) | 61.9% (13/21) | 90.0% (27/30) | 3/120 | 2788 ms |
| gemini-3.1-flash-lite, without | 63.3% (19/30) | 0.0% (0/30) | 61.9% (13/21) | 96.7% (29/30) | 1/145 | 1842 ms |

The wrong action rate went from 2/30 to 0/30 for the main configuration and to 0 in all four.
Task success for that configuration stayed at 80.0%; correct tool fell from 81.0% to 71.4%
and handoff correctness from 100% to 93.3%, partly because 4 router calls failed (HTTP 429
or 503) and those calls hand off. The two runs disagree on the size of the language layer's
gain: 3.3 and 16.6 points on 8 Dec, 23.3 and 3.4 points on 17 Dec. With 30 scenarios and one
run each, the honest reading is that the layer helps and the size is not pinned down.

The per scenario results of the first run were not saved (the runner now saves them), so the
diagnosis above comes from the code paths and the category table, not from transcripts.

## 3. Speech recognition, live (`live-speech-seed42`, `evidence/stt/transcripts.jsonl`)

28 Tier A clips made with four Gemini TTS voices. Conditions: clean, pink noise at 10 dB SNR,
and a 300 to 3400 Hz phone band. Many requests failed with HTTP 429 (the free quota), so the
number of transcribed clips per row is small. The n in the latency column shows how many
were transcribed.

| Model, condition | Transcribed | WER | CER | Phone | Order ID | Money | Latency p50 |
|---|---|---|---|---|---|---|---|
| 3.5-flash-lite, clean | 21/28 | 0.57 | 0.59 | 2/3 | 4/4 | 1/2 | 2.9 s |
| 3.5-flash-lite, noise | 22/28 | 0.60 | 0.58 | 2/4 | 3/4 | 1/2 | 3.5 s |
| 3.5-flash-lite, phone band | 20/28 | 0.76 | 0.73 | 1/2 | 3/3 | 1/2 | 3.0 s |
| 3.1-flash-lite, clean | 8/28 | 0.55 | 0.52 | 1/2 | 2/2 | n/a | 7.6 s |
| 3.1-flash-lite, noise | 7/28 | 0.37 | 0.39 | n/a | 2/2 | n/a | 5.0 s |
| 3.1-flash-lite, phone band | 5/28 | 0.79 | 0.81 | 0/1 | 1/1 | n/a | 3.4 s |
| 3.5-flash, clean only | 2/28 | 0.83 | 0.80 | 1/1 | 1/1 | n/a | 19.3 s |

**Rerun, 17 Dec 2026 (`live-speech-seed42-2026-12-17`).** Same 28 clips. This time almost
every request went through, so the comparison is no longer thin.

| Model, condition | Transcribed | WER | CER | Phone | Order ID | Money | Latency p50 / p95 |
|---|---|---|---|---|---|---|---|
| 3.1-flash-lite, clean | 28/28 | 0.49 | 0.46 | 5/6 | 4/4 | 3/3 | 2.8 s / 13.7 s |
| 3.1-flash-lite, noise | 28/28 | 0.53 | 0.52 | 5/6 | 4/4 | 2/3 | 2.3 s / 9.4 s |
| 3.1-flash-lite, phone band | 28/28 | 0.64 | 0.61 | 5/6 | 4/4 | 2/3 | 2.3 s / 9.1 s |
| 3.5-flash-lite, clean | 28/28 | 0.60 | 0.60 | 5/6 | 4/4 | 2/3 | 3.7 s / 12.1 s |
| 3.5-flash-lite, noise | 28/28 | 0.58 | 0.55 | 3/6 | 3/4 | 1/3 | 3.1 s / 11.8 s |
| 3.5-flash-lite, phone band | 28/28 | 0.75 | 0.73 | 5/6 | 4/4 | 2/3 | 3.0 s / 13.8 s |
| 3.5-flash, clean only | 18/28 | 0.54 | 0.56 | 3/4 | 2/2 | 2/2 | 33.6 s / 46.7 s |

On these 28 clips 3.1-flash-lite, the fallback STT, did at least as well as the primary
3.5-flash-lite on every entity column and was faster at p50. The clip set is small and all
synthetic, so the primary has not been changed on this evidence alone. The p95 latencies
(9 to 14 s) show long tails on the free tier.

Literal WER is high because the reference and the model choose different scripts for the same
word. For example, the reference says "order" and the model writes "অর্ডার". The reference
spells out digits ("কে টি আট সাত পাঁচ ছয় নয়") and the model writes "KTH87569". Entity accuracy
is the metric that matters for the agent. Rows with fewer than 10 transcribed clips are too
small to compare models; the 3.1 and 3.5-flash rows are reported only for completeness.
Switch point accuracy and concept WER are in the JSON.

## 4. Real time (`offline-seed42`)

Measured with the virtual call driver on the 28 synthetic clips, on audio time.

| Metric | Result |
|---|---|
| End of turn delay | p50 700 ms, p95 700 ms |
| False cut-offs with a 500 ms pause inside a turn | 0/28 |
| Pipeline time to first audio, mock providers | p50 31 ms, p95 42 ms (wall clock, so it moves with machine load) |
| Barge-in stop (detection window plus server) | p50 300 ms, p95 300 ms, 0 missed |
| False interruptions: cough, knock, echo leak, background TV | 0/20 each |

The end of turn delay is the configured 700 ms because the detector runs on audio time; the
number checks that no clip needed the 1300 ms extension wrongly. In the browser, one run with
a fake microphone (`evidence/probes/fake-mic-2026-12-11.md`) measured 281 ms from speech onset
in the captured audio to the server's stop event, and under 1 ms from that event to
`AudioBufferSourceNode.stop`. One run is an observation, not a percentile.

## 5. Voice (TTS), live

| Model | Lines | Failures | First audio p50 | Complete p50 |
|---|---|---|---|---|
| gemini-3.8-flash-lite-tts | 5 | 1 (HTTP 429) | 705 ms | 1622 ms |
| gemini-3.1-flash-tts-preview | 5 | 0 | 882 ms | 2833 ms |

## 6. End to end and cost

On 8 Dec the sequential STT, router and first TTS chunk test failed on all 10 turns with
HTTP 429. The 17 Dec rerun (`live-speech-seed42-2026-12-17`) measured 9 of 10 turns:

| Part | p50 | p90 |
|---|---|---|
| STT | 5.2 s | 5.8 s |
| Router | 0.9 s | 4.1 s |
| First TTS audio | 0.7 s | 0.8 s |
| Total after the end of turn | 6.7 s | 10.1 s |

Add the 0.7 s end of turn delay for the full gap: about 7.4 s at p50 from the caller
stopping to the agent speaking. That is far too slow for a phone call. STT is most of it:
here it ran whole turns through the batch API, slower than the 2.8 to 3.7 s per clip above.
Speculative STT in the live server hides part of this, which this test does not include.
A streaming STT provider is the fix to make next.

Cost, estimated at list prices read 8 Dec 2026 (a free tier key is billed nothing):

| Item | Estimate | Basis |
|---|---|---|
| STT | 0.0020 USD per minute of caller audio | 83 clips, 581 s |
| Router | 0.0003 USD per call | 491 calls |
| TTS | about 0.0012 USD per reply | 9 replies |
| Per call, 3.5-flash-lite with layer | about 0.0076 USD | 4.6 turns a call |
| Per solved call | about 0.0095 USD | 80% success |

## Not measured

- Real speakers of any group, region or age. No claim is made for them.
- Mobile networks.

## Commit IDs in the result files

On 11 Dec 2026 the git history was rewritten so the project's earlier working name appears
nowhere; every commit got a new ID and the final code did not change. The result files keep
the IDs recorded when they ran. They map to the current history as follows:

| Recorded in | Recorded commit | Current commit |
|---|---|---|
| `live-llm-seed42` | `9e8cd604a0` | `97a8a945af` |
| `live-speech-seed42` | `8b1da0b98b` | `2c77784b77` |
| `offline-seed42` | `e8ea301a58` | `32762b2fdb` |
| `live-speech-seed42-2026-12-17` | `2c065bc892` with uncommitted doc edits | `2c065bc892` plus the docs commit after it; no code changed |
