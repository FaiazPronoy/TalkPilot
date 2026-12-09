"""FastAPI server: the call WebSocket, demo data, benchmark results and the web UI."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import uuid
from dataclasses import asdict
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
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

log = logging.getLogger("talkpilot.server")
WEB_DIST = ROOT / "web" / "dist"
CLIPS_DIR = ROOT / "data" / "audio" / "tierA"


def load_clips() -> list[dict[str, Any]]:
    path = CLIPS_DIR / "manifest.jsonl"
    if not path.exists():
        return []
    return [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]


LOOPBACK = frozenset({"127.0.0.1", "localhost", "::1"})


def host_name(host: str | None) -> str:
    """The name part of a Host header: "127.0.0.1:8765" -> "127.0.0.1", "[::1]:80" -> "::1"."""
    if not host:
        return ""
    try:
        return (urlsplit("//" + host).hostname or "").lower()
    except ValueError:
        return ""


def same_origin(
    origin: str | None, host: str | None, allowed_hosts: frozenset[str] = LOOPBACK
) -> bool:
    """True unless a browser page from another site made the request.

    Browsers always send Origin on WebSocket handshakes and on POST requests, and a page
    cannot forge it. Without this check any website open in the browser could start live
    calls (spending the Gemini quota) or wipe the demo shop through 127.0.0.1. Clients
    that are not browsers (tests, the benchmark, curl) send no Origin and are allowed.
    The Vite dev proxy forwards the browser's Host, so the dev server passes too.

    A page can still match Origin and Host by DNS rebinding (its own domain resolving to
    127.0.0.1), so a browser request must also name an allowed host: loopback by default,
    plus TALKPILOT_HOST and TALKPILOT_ALLOWED_HOSTS.
    """
    if origin is None:
        return True
    if not host:
        return False
    name = host_name(host)
    if not (name in allowed_hosts or name.endswith(".localhost")):
        return False
    parts = urlsplit(origin)
    return parts.scheme in ("http", "https") and parts.netloc.lower() == host.lower()


def create_app() -> FastAPI:
    s = settings()
    limits = Limits()
    allowed_hosts = LOOPBACK | {h.lower() for h in s.allowed_hosts}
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

    @app.post("/api/reset", response_model=None)
    async def reset(request: Request) -> dict[str, Any] | JSONResponse:
        if not same_origin(
            request.headers.get("origin"), request.headers.get("host"), allowed_hosts
        ):
            return JSONResponse({"error": "cross_origin"}, status_code=403)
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
        if not same_origin(ws.headers.get("origin"), ws.headers.get("host"), allowed_hosts):
            await ws.close(code=1008)  # policy violation, before accepting
            return
        await ws.accept()
        client = ws.client.host if ws.client else "unknown"
        if not rate.allow(client):
            await ws.send_json({"type": "error", "error": "rate_limited"})
            await ws.close()
            return
        try:
            first = await asyncio.wait_for(ws.receive_json(), 10)
        except (TimeoutError, WebSocketDisconnect, ValueError):
            await ws.close()
            return
        if not isinstance(first, dict):
            await ws.close(code=1003)
            return
        held = 0.0
        if first.get("live") and s.gemini_key is not None:
            held = spend.reserve()
        want_live = held > 0
        store_tx = bool(first.get("store_transcript"))
        prov = build(s, live=want_live, phrases=phrases, cap_usd=held)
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

        def spawn(coro: Any) -> asyncio.Task[Any]:
            """Run a call task; forget it when done and log any error instead of losing it."""
            task = asyncio.create_task(coro)
            tasks.add(task)

            def done(t: asyncio.Task[Any]) -> None:
                tasks.discard(t)
                if not t.cancelled() and t.exception() is not None:
                    log.error("call %s task failed", call_id, exc_info=t.exception())

            task.add_done_callback(done)
            return task

        spawn(session.start())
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
                try:
                    data = json.loads(msg.get("text") or "{}")
                except ValueError:
                    data = None
                if not isinstance(data, dict):
                    await emit({"type": "error", "error": "bad_message"})
                    continue
                kind = data.get("type")
                if kind == "text" and data.get("text"):
                    spawn(session.push_text(str(data["text"])[:500]))
                elif kind == "playback":
                    try:
                        rid, played = int(data.get("id", 0)), float(data.get("played_ms", 0))
                    except (TypeError, ValueError):
                        continue
                    session.playback(rid, played)
                elif kind == "sim_clip" and isinstance(data.get("clip"), str):
                    clip = clips.get(data["clip"])
                    if clip is not None and (injecting is None or injecting.done()):
                        injecting = spawn(inject(clip))
                elif kind == "end":
                    await emit({"type": "ended", "phase": "ended", "summary": dm.summary()})
                    break
        except WebSocketDisconnect:
            pass
        finally:
            for t in list(tasks):
                t.cancel()
            if injecting:
                injecting.cancel()
            spend.settle(held, prov.gate.spent_usd)
            with contextlib.suppress(Exception):
                await prov.aclose()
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
