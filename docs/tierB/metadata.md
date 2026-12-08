# Tier B metadata format

Everything lives under `data/consented/`, which is in `.gitignore`.

```
data/consented/
  <speaker_id>/
    consent.json      signed consent record (typed in from the paper or form)
    clips/*.wav       16 kHz mono 16 bit, written by `talkpilot tierb add`
    clips.jsonl       one line per clip
  withdrawals.log     "<date> <speaker_id> removed <n> clips", nothing else
```

`consent.json`:

| Field | Type | Notes |
|---|---|---|
| speaker_id | string | Random ID such as `spk-7f3a`; never a name |
| signed_on | date | YYYY-MM-DD |
| consent_version | string | Version of consent-form.md that was signed |
| agrees_to_recording | bool | Required true |
| agrees_to_benchmark_use | bool | Required true |
| agrees_to_public_release | bool | Optional; false keeps audio private |
| age_18_or_over | bool | Required true |
| region, age_band, gender | string | Optional, self described |
| withdrawn | bool | Set by hand if a withdrawal arrives before deletion |

`clips.jsonl` rows: `file`, `speaker_id`, `text` (the prompt read), `sha256`,
`consent_version`, `public_release`, `added_on`, `synthetic: false`.

## Commands

```
set TALKPILOT_TIERB_APPROVED=1          (only after the owner approves Tier B)
talkpilot tierb add spk-7f3a --prompts prompts.txt a.wav b.wav c.wav
talkpilot tierb withdraw spk-7f3a
```

`add` refuses when approval is missing, when the consent record is missing or incomplete,
when the speaker is under 18, or when consent was withdrawn.

## Prompt list

Use the Tier A texts in `data/audio/tierA/manifest.jsonl` so Tier A and Tier B results can
be compared clip for clip. They contain only synthetic order IDs and phone numbers.
