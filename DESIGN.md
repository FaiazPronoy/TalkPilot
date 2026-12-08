---
name: TalkPilot console
description: "A switchboard operator's desk for a Banglish voice agent. Warm paper canvas, dark ink, one burnt orange signal color for the live line, one deep teal for the agent's voice. Dense and calm: everything a reviewer needs to judge a call is visible at once, with numbers set in a mono face so latency columns line up."

colors:
  canvas: "#F3EFE6"
  surface: "#FFFDF8"
  surface-sunk: "#EAE5D9"
  ink: "#1C1B18"
  ink-muted: "#55524A"
  ink-subtle: "#8A857A"
  hairline: "#DDD6C8"
  hairline-strong: "#C7BFAE"
  signal: "#C2410C"        # live line, primary action, mic on
  signal-ink: "#FFFFFF"
  signal-soft: "#FBE6DA"
  agent: "#0F5F5A"         # agent speech, agent state
  agent-soft: "#DCEEEB"
  ok: "#2F6B2F"
  ok-soft: "#E1EEDC"
  warn: "#8A5A00"
  warn-soft: "#F6EBCF"
  danger: "#A3261B"
  danger-soft: "#F7DEDA"
  # latency waterfall segments
  seg-eot: "#B7AE9C"
  seg-stt: "#7C8B6F"
  seg-llm: "#0F5F5A"
  seg-tool: "#8A5A00"
  seg-tts: "#C2410C"

typography:
  ui: "Hind Siliguri, system-ui, sans-serif"   # covers Bangla and Latin in one face
  mono: "IBM Plex Mono, ui-monospace, monospace" # numbers, ids, timings
  scale:
    title: { size: 22px, weight: 600, line: 1.25 }
    section: { size: 15px, weight: 600, line: 1.3 }
    body: { size: 15px, weight: 400, line: 1.55 }
    small: { size: 13px, weight: 400, line: 1.45 }
    micro: { size: 12px, weight: 500, line: 1.3 }
    stat: { size: 28px, weight: 500, line: 1.1, family: mono }

spacing: [4, 8, 12, 16, 24, 32, 48]
radius: { sm: 6px, md: 10px, lg: 14px, pill: 999px }
shadow:
  card: "0 1px 0 #DDD6C8"
  raised: "0 1px 2px rgba(28,27,24,0.08), 0 4px 12px rgba(28,27,24,0.06)"
---

# TalkPilot console

## Idea

A telephone switchboard desk, not a chat app. The page is a working surface with three
columns: the line (controls and caller tools), the conversation, and the instruments
(tools called, latency, summary). Paper colours keep it warm and readable for long
review sessions; colour is reserved for meaning.

## Rules

- Colour carries meaning only. Signal orange means the line is live or an action is
  primary. Teal means the agent. Green, amber and red are results. Nothing is decorative.
- No gradients, glows, glass, emoji or icon tiles. Icons are 1.5 px stroke SVGs (lucide).
- Numbers (ms, ids, phone numbers, percentages) are always in the mono face, right aligned
  in tables.
- Bangla text uses Hind Siliguri at body size or larger; never below 13 px.
- Hit targets: 32 px minimum on desktop controls, 44 px on touch. The main call button is
  56 px.
- Every async action shows a spinner and disables itself while pending.
- Motion: only the mic level meter and state changes move. 150 ms ease-out. Respect
  prefers-reduced-motion.
- The AI disclosure line is always visible on the call screen.
- Layout: three columns from 1180 px, two from 820 px (instruments drop below), one column
  on phones with the call control pinned at the top.
