---
version: 1
slug: "web-src-app-tsx"
primary_target: "web/src/App.tsx"
related_targets: ["web/src/CallView.tsx"]
---

Scope: whole web console (Call, TalkPilotBench). Mode: operate.
Audience: shop staff reviewing calls and reviewers testing the agent. Task: run a call (mic, typed or clips), follow what was heard, understood and done, judge latency.

## Direction contract

THESIS: A call is woven from two threads, the caller and the agent, and every action is a check where they cross. Refuses the hosted voice-agent default of dark slate chat bubbles with a green live dot and metric cards.

OWN-WORLD: A helpline robot with a headset at the head of the instruments column, its face following the call. Sky ground (#E6ECF8 light, #0F1430 dark), indigo band #1E2A78, indigo #2E43C4 for the agent, coral madder #D13B33 for the caller, the live line and the call button, turmeric #F2A71B only for tool calls; speech bubbles, sound bars and phones drift up behind the cards. No strip under the band. Atkinson Hyperlegible for the Latin UI, Kalpurush (Bangladeshi, OFL) for Bangla, Martian Mono for ids, phones and milliseconds.

STORY: The tester starts a call, sees each caller line marked with the madder thread and each agent line with indigo, sees a turmeric check appear when a tool runs, and reads the latency of every stage on one fixed scale. The AI disclosure stays visible.

FIRST VIEWPORT: Desktop 1180px+: indigo top band (TalkPilot, Call and TalkPilotBench tabs, key and synthetic data status) over three columns: Line (disclosure, 56px call button, text call, switches, test customers), Conversation (turns with thread marks and inline tool checks, caller input), Instruments (tools, latency waterfall, summary). Phone: call control pinned at top, conversation fills the screen, instruments below.

FORM: Gamcha check, position 4 of 7 on the grounded list; seed:ef03b80a4d37aa56. Raises: one fixed millisecond ramp for every latency bar (Star atlas); live call owns the phone screen (Vertical feed); times right-aligned in one column (j-card); one eleven-step neutral ramp (Exposure record).

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
