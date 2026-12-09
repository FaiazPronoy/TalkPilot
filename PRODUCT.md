# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users
Two audiences, weighted equally (owner's answer, 9 Dec 2026):
- Staff of Bangladeshi Facebook-commerce shops who answer and review helpline calls: they need to see what the caller said, what the agent did, and whether it was safe.
- Reviewers and interviewers judging the engineering: they try a call (microphone, typed text or synthetic clips) and read the tools called, the latency of each stage, and the benchmark.

## Product Purpose
A real-time voice helpline agent for callers who mix Bangla, English and romanized Bangla. It verifies callers, looks up orders, changes addresses, cancels and starts returns, and hands off to a human with a summary. It never acts on a model guess: every write is read back and needs an explicit yes, and writes need the order ID. Success: a call ends with the right action or an honest handoff, never silence.

## Positioning
A deterministic Banglish layer (numbers, phones, order IDs, money, dates, Dhaka addresses, yes/no) and a code-enforced policy sit between speech and actions. Every model chain falls back offline to rules, so the console works with no API key.

## Operating Context
Two views: Call (line controls, test customers, conversation, tools called, latency waterfall, call summary) and TalkPilotBench (benchmark results). Runs locally on port 8765. Data is synthetic; the AI disclosure line is always visible on the call screen.

## Capabilities and Constraints
- FastAPI WebSocket, AudioWorklet mic capture, React + Vite web app in `web/`, lucide-react icons.
- Frontend-only redesign: socket protocol, API shapes and behaviour stay. Every feature and fact stays.
- Light and dark themes both required (owner, 9 Dec 2026).
- Bangla text never below 13px.

## Brand Commitments
- Name "TalkPilot". Disclosure that the agent is an AI stays visible on the call screen.
- No em or en dashes anywhere. No emoji.
- Colour combination must not overlap the owner's other projects (cream/clay, manila/cobalt, plum/lime, green/mango, mint on black, cool grey with yellow or red, navy/cyan, Linear lavender, crimson on black) or the new Proman look.

## Evidence on Hand
Synthetic customers and orders, synthetic caller clips, TalkPilotBench results in `evidence/bench/` and `docs/`. No real shop, caller, or user count: never invent them.

## Product Principles
- Show what was heard, what was understood and what was done, in that order.
- A write is never silent: the read-back and the caller's yes are visible.
- Latency is shown per stage, in milliseconds, so a reviewer can judge it.
- Offline fallbacks are a feature, labelled plainly.

## Accessibility & Inclusion
WCAG AA contrast, keyboard access, visible focus, 44px touch targets on phones, zoom never blocked, reduced motion respected, spinner on every pending action.
