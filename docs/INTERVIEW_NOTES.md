# Interview notes: the 12 hardest decisions

1. **Build the pipeline instead of using Pipecat or LiveKit.** The interesting work sits
   between STT and the policy, and a framework would have added aiortc, PyAV and a server
   on a drive with 5 GB free. Cost: no telephony transport, no jitter buffer. A plain
   asyncio loop let every timing test run in pytest on audio time.

2. **The model proposes, code decides.** A probe showed a model calling `cancel_order` on
   turn one with no verification. So the model returns one function call, which becomes a
   proposal; verification, ownership, business rules, read-back and idempotency are code.

3. **No model-written replies.** Every spoken line is a Bangla template filled from tool
   results. The agent cannot state a wrong price or a success that did not happen. Cost:
   less natural variety.

4. **Consent is a word, not an interpretation.** The live benchmark found Gemini reading
   "eto proshno keno, kore felen" (why so many questions, just do it) as yes, which
   produced 2 wrong writes in 30 scenarios. Fix: a write needs a yes word that the
   deterministic layer sees, whatever the model says. A yes to a read-back the caller
   interrupted triggers the read-back again.

5. **Turn taking on audio time with a language hint.** 700 ms of silence ends a turn;
   1300 ms when the words so far look unfinished ("amar number holo zero one seven").
   A learned end of turn model would be better but needs Bangla training data I do not
   have.

6. **Speculative STT.** Start transcribing at 300 ms of silence and keep the result if the
   caller stays quiet. It trades some wasted STT calls for a shorter gap.

7. **Barge-in knows what was heard.** The browser reports played milliseconds every 100 ms.
   When the caller interrupts, the transcript keeps only what was played, and a pending
   write cannot be confirmed against half a read-back.

8. **A rule NLU as the last fallback.** Every chain ends in something that needs no
   network, so a provider outage gives a working (narrower) agent instead of silence.
   STT has no offline option: one failure asks to repeat, two hand off.

9. **Deterministic parsers for numbers, phones, money, dates and addresses.** Bangla has a
   separate word for each number up to 99 and callers mix three ways of saying digits. A
   parser is testable and never invents a digit; the model only sees its output.

10. **Honest ablation.** The offline suite shows the layer taking the rule system from
    53.6% to 100%, but the simulated caller and the rule NLU share vocabulary, so that
    overstates it. The live run with Gemini is the honest number and is reported next to
    it.

11. **Synthetic voices only.** Tier A audio is Gemini TTS. Real voices need consent, so the
    consent form, intake tool and withdrawal process exist and refuse to run without
    approval. Results are never claimed for speaker groups that were not tested.

12. **011 phone prefix.** Synthetic customers need realistic numbers that can never reach
    a real person. 011 was Citycell's prefix and has been dead since 2016.
