"""FastAPI server: the call WebSocket, demo data, benchmark results and the web UI."""

from __future__ import annotations

import asyncio
import json
import uuid
from dataclasses import asdict
from pathlib import Path
from typing import Any

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from talkpilot.config import EVIDENCE, ROOT, settings
from talkpilot.dialogue.manager import DialogueManager
from talkpilot.observability.trace import CallStore
from talkpilot.providers.factory import build
from talkpilot.providers.mock import load_phrases
from talkpilot.realtime.audio import FRAME, IN_RATE, f32_to_pcm, read_wav, resample
from talkpilot.realtime.session import CallSession
from talkpilot.safety.guards import Limits, RateLimiter, SpendMeter
from talkpilot.sim import pick
from talkpilot.tools.db import connect
from talkpilot.tools.seed import seed
from talkpilot.tools.shop import Shop

WEB_DIST = ROOT / "web" / "dist"
CLIPS_DIR = ROOT / "data" / "audio" / "tierA"


def load_clips() -> list[dict[str, Any]]:
    path = CLIPS_DIR / "manifest.jsonl"
    if not path.exists():
        return []
    return [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]


def create_app() -> FastAPI:
    s = settings()
    limits = Limits()
    app = FastAPI(title="TalkPilot", docs_url=None, redoc_url=None)
    Path(s.db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = connect(s.db_path)
    if conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0] == 0:
        seed(conn, seed=42, today=s.today)
    shop = Shop(conn, s.today)
    store = CallStore(Path(s.db_path).parent / "calls.db")
    rate = RateLimiter(limits.calls_per_window, limits.window_seconds)
    spend = SpendMeter(limits.spend_per_call_usd, limits.spend_per_day_usd)
    phrases = load_phrases()
    clips = {c["id"]: c for c in load_clips()}

    @app.get("/api/health")
    async def health() -> dict[str, Any]:
        return {"ok": True}

    @app.get("/api/config")
    async def config() -> dict[str, Any]:
        return {
            **s.redacted(),
            "phrases": len(phrases),
            "clips": len(clips),
            "spend_today_usd": round(spend.day_total, 4),
            "limits": asdict(limits),
        }

    @app.get("/api/demo")
    async def demo() -> dict[str, Any]:
        customers = []
        for status in ("placed", "packed", "dispatched", "delivered"):
            c = pick(shop, status)
            customers.append({k: c[k] for k in ("name", "name_bn", "phone", "order_id", "status")})
        return {"customers": customers, "clips": list(clips.values())}

    @app.post("/api/reset")
    async def reset() -> dict[str, Any]:
        for table in (
            "items",
            "orders",
            "customers",
            "actions",
            "returns",
            "handoffs",
            "order_events",
        ):
            conn.execute(f"DELETE FROM {table}")  # noqa: S608 - fixed table names
        info = seed(conn, seed=42, today=s.today)
        return {"ok": True, "orders": info.orders}

    @app.get("/api/calls")
    async def calls() -> list[dict[str, Any]]:
        return store.recent()

    @app.get("/api/bench")
    async def bench_index() -> list[dict[str, Any]]:
        out = []
        for p in sorted((EVIDENCE / "bench").glob("*.json")):
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                continue
            out.append({"name": p.stem, "meta": d.get("meta", {}), "summary": d.get("summary", {})})
        return out

    @app.get("/api/bench/{name}")
    async def bench_file(name: str) -> JSONResponse:
        p = EVIDENCE / "bench" / f"{name}.json"
        if not p.resolve().is_relative_to((EVIDENCE / "bench").resolve()) or not p.exists():
            return JSONResponse({"error": "not found"}, status_code=404)
        return JSONResponse(json.loads(p.read_text(encoding="utf-8")))

    @app.websocket("/ws/call")
    async def call(ws: WebSocket) -> None:
        await ws.accept()
        client = ws.client.host if ws.client else "unknown"
        if not rate.allow(client):
            await ws.send_json({"type": "error", "error": "rate_limited"})
            await ws.close()
            return
        try:
            first = await asyncio.wait_for(ws.receive_json(), 10)
        except (TimeoutError, WebSocketDisconnect, json.JSONDecodeError):
            await ws.close()
            return
        want_live = bool(first.get("live")) and s.gemini_key is not None and spend.can_spend(0.0)
        store_tx = bool(first.get("store_transcript"))
        prov = build(
            s,
            live=want_live,
            phrases=phrases,
            cap_usd=min(limits.spend_per_call_usd, limits.spend_per_day_usd - spend.day_total),
        )
        call_id = uuid.uuid4().hex[:12]
        dm = DialogueManager(
            shop, prov.llm, call_id=call_id, today=s.today, limits=limits, store_transcript=store_tx
        )
        send_lock = asyncio.Lock()

        async def emit(ev: dict[str, Any]) -> None:
            async with send_lock:
                await ws.send_text(json.dumps(ev, ensure_ascii=False))

        async def emit_audio(b: bytes) -> None:
            async with send_lock:
                await ws.send_bytes(b)

        session = CallSession(dm, prov.stt, prov.tts, emit, emit_audio)
        await emit(
            {
                "type": "hello",
                "call_id": call_id,
                "live": prov.live,
                "providers": {"stt": prov.stt.name, "llm": prov.llm.name, "tts": prov.tts.name},
                "store_transcript": store_tx,
            }
        )
        tasks: set[asyncio.Task[Any]] = set()
        tasks.add(asyncio.create_task(session.start()))
        injecting: asyncio.Task[None] | None = None

        async def inject(clip: dict[str, Any]) -> None:
            x, rate_hz = read_wav(CLIPS_DIR / clip["file"])
            x = resample(x, rate_hz, IN_RATE)
            if not prov.live:
                prov.replay.expect(clip["text"])
            await emit(
                {"type": "sim_clip", "id": clip["id"], "text": clip["text"], "synthetic": True}
            )
            step = FRAME * 5  # 100 ms per send, paced in real time
            for i in range(0, x.size, step):
                await session.push_audio(f32_to_pcm(x[i : i + step]))
                await asyncio.sleep(0.1)
            silence = bytes(FRAME * 2 * 5)
            for _ in range(15):  # 1.5 s of silence so the turn can end
                await session.push_audio(silence)
                await asyncio.sleep(0.1)

        try:
            while True:
                msg = await ws.receive()
                if msg.get("type") == "websocket.disconnect":
                    break
                if msg.get("bytes") is not None:
                    await session.push_audio(msg["bytes"])
                    continue
                data = json.loads(msg.get("text") or "{}")
                kind = data.get("type")
                if kind == "text" and data.get("text"):
                    tasks.add(asyncio.create_task(session.push_text(str(data["text"])[:500])))
                elif kind == "playback":
                    session.playback(int(data.get("id", 0)), float(data.get("played_ms", 0)))
                elif kind == "sim_clip" and data.get("clip") in clips:
                    if injecting is None or injecting.done():
                        injecting = asyncio.create_task(inject(clips[data["clip"]]))
                elif kind == "end":
                    await emit({"type": "ended", "phase": "ended", "summary": dm.summary()})
                    break
        except WebSocketDisconnect:
            pass
        finally:
            for t in tasks:
                t.cancel()
            if injecting:
                injecting.cancel()
            spend.add(prov.gate.spent_usd)
            store.save(
                call_id,
                session.started,
                dm.summary(),
                session.traces,
                dm.state.history if store_tx else None,
            )

    if WEB_DIST.exists():
        app.mount("/assets", StaticFiles(directory=WEB_DIST / "assets"), name="assets")

        @app.get("/{path:path}", response_model=None)
        async def spa(path: str) -> FileResponse | JSONResponse:
            if path.startswith(("api/", "ws/")):
                return JSONResponse({"error": "not found"}, status_code=404)
            f = (WEB_DIST / path).resolve()
            if path and f.is_file() and f.is_relative_to(WEB_DIST.resolve()):
                return FileResponse(f)
            return FileResponse(WEB_DIST / "index.html", headers={"Cache-Control": "no-cache"})

    return app
