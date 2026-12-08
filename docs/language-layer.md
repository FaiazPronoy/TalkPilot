# The Banglish language layer

`talkpilot/language` turns what STT wrote into values the policy can check. It is plain Python,
deterministic, and keeps the raw text next to every value (`NormalizedUtterance.raw` and
each `Entity.span`).

## What it handles

Output below is copied from `normalize()` on 8 Dec 2026 (shop date 8 Dec 2026, a Tuesday).
The "naive" column is `normalize_naive()`, the ablation baseline: ASCII keywords and regular
expressions only.

| Caller said | Layer | Naive |
|---|---|---|
| ami order KT শূন্য দুই এক পাঁচ নয় cancel korte chai | order_id `KT-02159` | nothing |
| amar number zero one seven double one two three four five six seven | phone `01711234567` | nothing |
| ek hajar pachsho taka | money `1500` | nothing |
| দেড় হাজার টাকা | money `1500` | nothing |
| agami shukrobar deliver hobe? | date `2026-12-11` | nothing |
| notun thikana mirpur 10, road 3, basa 12, mosjider pashe | Mirpur, sector 10, road 3, house 12, landmark | same (ASCII address) |

Pieces:

- `text.py`: Unicode folding, Bangla and ASCII digits, script detection, tokenizer that keeps
  Bangla words whole.
- `numbers.py`: Bangla 0 to 99 (each number has its own word in Bangla), romanized forms
  with spelling variants, English words, hajar/lakh/koti multipliers, দেড়/আড়াই, সাড়ে/পৌনে,
  "double five", "pachsho" glued forms, digit by digit runs.
- `entities.py`: phones (`01[1-9]` plus 8 digits, partial phones are kept so the agent can
  ask for the rest), order IDs (`KT-ddddd`; bare digits only when the agent asked for an
  ID), money, dates (kal means yesterday or tomorrow by verb tense), Dhaka addresses
  with areas from a gazetteer, sector, road, house, block letter, flat and landmark.
- `lexicon.py`: intent words in three scripts (cancel, status, address, return, yes, no,
  repeat, human, and so on). "accha" and "hmm" are acknowledgements, not consent.
  Injection phrases, anger words and sensitive topics are listed here too.
- `normalizer.py`: fuzzy matching for content words only, negation within three tokens of
  an action word ("cancel korben na" is a no), and `looks_unfinished()` for turn taking.
- `speakable.py`: how the agent reads values back: phones in groups of digits, order IDs
  letter by letter, money in words. Read-backs are the second line of defence after
  parsing.

## Where it is used

1. Turn taking: `looks_unfinished("amar number holo zero one seven")` extends the end of
   turn wait from 700 ms to 1300 ms.
2. Understanding: the rule NLU is built on it; the Gemini router receives the parsed
   entities as context and its arguments are re-parsed by the layer before the policy sees
   them.
3. Confirmation: yes, no and acknowledgement are decided by the layer, never by the model.

## Measured value (ablation)

See [benchmark.md](benchmark.md). In short: on the 360 scenario offline suite the layer
takes task success from 53.6% to 100% with the rule understander. With Gemini on 30
scenarios it adds 3.3 points for gemini-3.5-flash-lite and 16.6 points for
gemini-3.1-flash-lite. The offline number overstates real world value because the
simulated caller and the rule NLU share vocabulary; the live number is the honest one.

## Known gaps

- Landmarks keep the possessive ending ("mosjider") instead of the base word.
- No support for Sylheti or Chittagonian, and no tests on regional speech.
- Addresses outside the Dhaka gazetteer are recognised only by city name.
