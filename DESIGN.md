# TalkPilot design system

Idea: a helpline robot. A friendly robot with a headset sits in the corner of the call view and acts out the call: it talks while the agent speaks, its ear cups light while the caller speaks, and it looks up while it thinks. Indigo is the agent, madder (a coral red) is the caller and the live line, turmeric marks the moment a tool ran, all on a cool sky ground with speech bubbles, sound bars and phones drifting up behind the cards.

Mode: Operate. The console is used during a call, so the state of the line, the transcript and what the agent did must read at a glance.

## Colour

Light is the default; dark follows the system or the switch in the footer, saved as `talkpilot-theme`.

| Token | Light | Dark | Use |
|---|---|---|---|
| ground | #E6ECF8 | #0F1430 | page, sky |
| surface | #FFFFFF | #171D40 | cards |
| sunk | #DCE4F3 | #222A55 | quiet fills, meter track, robot stage |
| ink | #151A2E | #EEF1FF | body text |
| ink-muted | #454B63 | #BCC3E6 | secondary text |
| ink-subtle | #5E647C | #9AA2CC | meta |
| hair | #CBD5EA | #2B3466 | dividers |
| hair-strong | #AEBAD6 | #414B85 | input borders |
| band | #1E2A78 | #0B1036 | the top band |
| indigo | #2E43C4 | #8EA0FF | agent thread, speaking state |
| indigo-soft | #E2E8FB | #222C66 | agent turns, AI disclosure |
| madder | #D13B33 | #FF6B61 | caller thread, call button, input meter, focus of the composer |
| madder-soft | #FCE3E1 | #3D1F2A | caller speaking state |
| turmeric | #F2A71B | #FFC048 | tool call checks, active tab, focus ring |
| turmeric-soft | #FDF0D3 | #3A2F16 | dry run tags, thinking state |
| ok | #2F6B3A | #7CC48A | tool done |
| on-madder | #FFFFFF | #1A0B0A | text on the call button |
| bot, bot-face, bot-2, bot-3 | #2E43C4, #F4F7FF, #E0473F, #F2A71B | #4C62E8, #0F1430, #FF6B61, #FFC048 | the robot's body, face screen, headset and lights |
| danger | #9B1C1C | #F08A85 | tool failed, errors |

Latency segments: end of turn grey, speech to text pale indigo, understanding indigo, tools turmeric, first audio madder.

The palette is kept apart from the owner's other projects (no plum, clay, mint, mango, manila, pencil yellow, crimson on black or Linear lavender). Light text on the band and on cards passes WCAG AA; on the dark call button the label is near black.

## Type

- Interface: Atkinson Hyperlegible 400 and 700, chosen for legibility at a glance during a call.
- Bangla: Kalpurush 400 by the Bangladeshi designer Tanbin Islam Siyam (SIL OFL 1.1), used for customer names, agent replies and the robot's bubbles. Shipped as WOFF2 for Bangla code points only, scaled 108% to sit level with Atkinson.
- IDs, phone numbers, tool names, timings: Martian Mono 400 and 500, tabular.
- Scale (px): 11 tags, 12 meta, 13 small, 15 body, 16 transcript (line height 1.65), 17 state name, 18 wordmark.

## Space, radius, shadow

- 4px grid: 4, 8, 12, 16, 24, 32.
- Radius: 4 for tags, 8 for controls, 10 for cards.
- Light theme: one hairline shadow on cards. Dark theme: none, depth comes from surface steps.

## Components

- Top band: indigo, 56px, wordmark with the robot head mark, tabs with a turmeric underline when active, key status as quiet text with a dot. No strip under it.
- Background: 34 small outline shapes (speech bubble, sound bars, phone, wave) in indigo, madder and turmeric at about a third opacity, drifting up and fading. They sit behind the cards, which stay solid.
- Robot stage: a 168px robot on a sunk half disc at the head of the instruments column, with its speech bubble to its left, so no card ever covers it. Its mood follows the call: greeting (talks, waves, bubbles cycle through four lines) before a call, listening, hearing (ear cups pulse, bubble "শুনছি"), thinking (eyes up, three dots, bubble "এক মিনিট, দেখছি"), speaking (mouth and chest bars move, bubble shows the agent's last line) and ended (waves, "কল শেষ, ধন্যবাদ"). Hidden below 1180px.
- Empty conversation: a 120px robot over a "জি, বলুন" tag.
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

Turns rise in over 220ms, state colours change over 150ms, all on `cubic-bezier(0.22, 1, 0.36, 1)`. The robot bobs (3.2s), blinks (4.5s), talks (0.38s) and pops a new bubble in over 360ms; background shapes drift for 14 to 30s each. Reduced motion stops all of it, shows the first greeting bubble still, and slows the spinner.

## Voice

Short and plain. The agent always says it is an AI. No exclamation marks, no hype, no em or en dashes.
