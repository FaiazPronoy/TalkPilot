# TalkPilot design system

Idea: a gamcha check. A call is woven from two threads, the caller's and the agent's, on undyed cotton. Indigo is the agent, madder red is the caller and the live line, turmeric marks the moment a tool ran. An indigo band with one narrow woven strip under it is the only decoration.

Mode: Operate. The console is used during a call, so the state of the line, the transcript and what the agent did must read at a glance.

## Colour

Light is the default; dark follows the system or the switch in the footer, saved as `talkpilot-theme`.

| Token | Light | Dark | Use |
|---|---|---|---|
| ground | #EEEEE8 | #14161F | page, undyed cotton |
| surface | #FAFAF7 | #1B1E29 | cards |
| sunk | #E4E4DC | #242837 | quiet fills, meter track |
| ink | #1C1D22 | #ECEDF2 | body text |
| ink-muted | #4A4B53 | #B7BACB | secondary text |
| ink-subtle | #63656D | #9699AD | meta |
| hair | #D6D6CD | #2D3142 | dividers |
| hair-strong | #BDBDB3 | #41465B | input borders |
| band | #2C3577 | #1E2552 | the top band |
| indigo | #2C3577 | #8F9BE0 | agent thread, speaking state |
| indigo-soft | #E3E5F1 | #232A4C | agent turns, AI disclosure |
| madder | #A6343C | #C4454E | caller thread, call button, input meter, focus of the composer |
| madder-soft | #F5E2E3 | #3A2027 | caller speaking state |
| turmeric | #D49A1B | #E2B04A | tool call checks, active tab, focus ring |
| turmeric-soft | #F6EBCD | #362D1B | dry run tags, thinking state |
| ok | #2F6B3A | #7CC48A | tool done |
| danger | #9B1C1C | #F08A85 | tool failed, errors |

Latency segments: end of turn grey, speech to text pale indigo, understanding indigo, tools turmeric, first audio madder.

The palette is kept apart from the owner's other projects (no navy, plum, clay, mint, mango, manila, cobalt, pencil yellow, crimson on black or Linear lavender).

## Type

- Interface: Atkinson Hyperlegible 400 and 700, chosen for legibility at a glance during a call.
- Bangla: Tiro Bangla 400, used for customer names and agent replies.
- IDs, phone numbers, tool names, timings: Martian Mono 400 and 500, tabular.
- Scale (px): 11 tags, 12 meta, 13 small, 15 body, 16 transcript (line height 1.65), 17 state name, 18 wordmark.

## Space, radius, shadow

- 4px grid: 4, 8, 12, 16, 24, 32.
- Radius: 4 for tags, 8 for controls, 10 for cards.
- Light theme: one hairline shadow on cards. Dark theme: none, depth comes from surface steps.

## Components

- Top band: indigo, 56px, wordmark with the woven mark, tabs with a turmeric underline when active, key status as quiet text with a dot. Under it a 6px strip of madder and turmeric threads.
- Line card: AI disclosure in indigo-soft, the state ring (listening ink, caller madder, thinking turmeric, speaking indigo), the input meter, the 56px call button in madder and the end button in ink.
- Turns: a small thread swatch beside the speaker name (indigo or madder), never a coloured left border. Agent turns sit on indigo-soft, caller turns on surface with a hairline.
- Tool call in the transcript: a turmeric square and one mono line, "cancel_order dry run, waiting for a yes", where it happened.
- Tool panel: ruled rows with an ok, dry run or error tag, the tool, the time and the arguments.
- Latency: one bar per turn on a fixed scale (2 s, or the next half second above the slowest turn) with the scale drawn under it.
- TalkPilotBench: ruled figure list, label left, value right; tables with right aligned mono numbers.
- Footer: the synthetic data note and the theme switch as a text link.
- Every async button shows a spinner while pending.

## Layout

- Desktop: three columns, line and lists (320px), the conversation, the instruments (360px).
- Below 1180px the instruments move under the first two columns; below 820px everything stacks with the call controls first.

## Motion

Turns rise in over 220ms, state colours change over 150ms, all on `cubic-bezier(0.22, 1, 0.36, 1)`. Reduced motion turns it off and slows the spinner.

## Voice

Short and plain. The agent always says it is an AI. No exclamation marks, no hype, no em or en dashes.
