# Plan

Branch `build/v1`. A milestone ends only when its tests pass and its proof is saved.

| Milestone | Output | Proof |
|---|---|---|
| M0 | Research, provider probes, spec, repo | `docs/research.md`, `evidence/probes/*.json` |
| M1 | SQLite shop with seeded synthetic data, 8 tools, text simulator with mock providers | `talkpilot sim --script cancel` transcript |
| M2 | Parsers for digits, numbers, money, phone, order ID, dates, areas; normalizer | Unit tests, property tests |
| M3 | Dialogue manager, verification, confirmation, handoff summary, safety guards | Bypass tests |
| M4 | FastAPI WebSocket voice loop, browser capture and playback | Browser screenshot of a live call |
| M5 | VAD, end of turn, barge-in, provider fallback chain | Timed tests with synthetic audio |
| M6 | Traces, latency waterfall, cost meter, call UI | Desktop and phone screenshots |
| M7 | TalkPilotBench: 300+ scenarios, audio tier A, metrics, ablation, `talkpilot bench --suite offline --seed 42` | `evidence/bench/offline-seed42.json` |
| M8 | Gemini STT, LLM, TTS comparison on a fixed subset | `evidence/bench/live-*.json` |
| M9 | Failure injection, limits, rate and spend caps | Failure tests |
| M10 | README, docs, demo script, final report | `docs/FINAL_REPORT.md` |
