# Licences of third party parts

TalkPilot itself is all rights reserved (see `LICENSE`).

| Part | Use | Licence or terms |
|---|---|---|
| FastAPI, Starlette | server | MIT, BSD 3 clause |
| uvicorn, httpx | server, HTTP client | BSD 3 clause |
| numpy | audio maths | BSD 3 clause |
| typer | CLI | MIT |
| pytest, pytest-asyncio, hypothesis, ruff, mypy | development only | MIT, Apache 2.0, MPL 2.0 (hypothesis) |
| httpx2 | test client, development only | BSD 3 clause |
| React, React DOM, Vite, @vitejs/plugin-react, TypeScript | web console | MIT, Apache 2.0 (TypeScript) |
| lucide-react | icons | ISC |
| Atkinson Hyperlegible (via @fontsource) | Latin UI font | SIL Open Font License 1.1 |
| Kalpurush 0.258 by Tanbin Islam Siyam, from github.com/potasiyam/Kalpurush, converted to WOFF2 unchanged (`web/src/fonts/kalpurush/`) | Bangla text | SIL Open Font License 1.1 per the repository LICENSE (the font file's own metadata still says 1.0); Reserved Font Name "Kalpurush"; licence text in `web/src/fonts/kalpurush/OFL.txt` |
| Martian Mono (via @fontsource) | numbers, IDs and timings | SIL Open Font License 1.1 |
| Gemini API (STT, routing, TTS) | live mode and Tier A audio | Google Gemini API Terms of Service and Additional Terms; usage on the owner's key |
| Gemini TTS prebuilt voices (Kore, Puck, Charon, Leda) | Tier A synthetic caller audio | Generated output under the Gemini API terms; no real person's voice was cloned |

No dataset with human voices is used. No model weights are shipped.
