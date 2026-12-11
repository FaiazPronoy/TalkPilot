"""One call: audio frames in, transcripts, tool events and agent audio out.

Transport agnostic: the WebSocket server and the benchmark drive the same class.
Turn decisions use audio time from the frames, so a benchmark replay is exact.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import struct
import time
from collections.abc import Awaitable, Callable
from typing import Any

import numpy as np

from talkpilot.dialogue import replies as R
from talkpilot.dialogue.manager import DialogueManager
from talkpilot.dialogue.types import AgentTurn
from talkpilot.language.normalizer import looks_unfinished
from talkpilot.observability.trace import TurnTrace
from talkpilot.providers.base import STT, TTS, ProviderError
from talkpilot.realtime.audio import F32, FRAME, FRAME_MS, IN_RATE, f32_to_pcm, pcm_to_f32
from talkpilot.realtime.vad import TurnConfig, TurnDetector, TurnEvent

log = logging.getLogger("talkpilot.session")
Emit = Callable[[dict[str, Any]], Awaitable[None]]
EmitAudio = Callable[[bytes], Awaitable[None]]
PREROLL_FRAMES = 10  # keep 200 ms before speech start so the first syllable is not lost
FILLER_AFTER_S = 0.8


def _log_failure(task: asyncio.Task[Any]) -> None:
    """Retrieve a background task's error so it is logged, not silently dropped."""
    if task.cancelled():
        return
    exc = task.exception()
    if exc is not None and not isinstance(exc, ProviderError):
        log.error("call task failed", exc_info=exc)


def audio_header(reply_id: int, seq: int) -> bytes:
    return struct.pack("<II", reply_id, seq)


class CallSession:
    def __init__(
        self,
        dm: DialogueManager,
        stt: STT,
        tts: TTS,
        emit: Emit,
        emit_audio: EmitAudio,
        *,
        turn_cfg: TurnConfig | None = None,
        realtime_playback: bool = True,
    ) -> None:
        self.dm = dm
        self.stt = stt
        self.tts = tts
        self.emit = emit
        self.emit_audio = emit_audio
        self.detector = TurnDetector(cfg=turn_cfg or TurnConfig())
        self.detector.incomplete = self._incomplete_verdict
        self.realtime_playback = realtime_playback
        self.state = "idle"
        self.traces: list[TurnTrace] = []
        self._cost_seen = 0.0
        self.barge_ins: list[dict[str, Any]] = []
        self.started = time.time()
        self._pending = b""
        self._buf: list[F32] = []
        self._preroll: list[F32] = []
        self._spec_task: asyncio.Task[str] | None = None
        self._spec_frames = 0
        self._turn_task: asyncio.Task[None] | None = None
        self._speak_task: asyncio.Task[None] | None = None
        self.reply_id = 0
        self.reply_text = ""
        self.sent_ms = 0.0  # agent audio sent for the current reply
        self.played_ms = 0.0  # agent audio the client says it has played
        self.reply_streaming = False
        self.stt_failures = 0
        self.turn_no = 0
        self.lock = asyncio.Lock()

    # state ------------------------------------------------------------------

    @property
    def agent_speaking(self) -> bool:
        return self.reply_streaming or self.played_ms + 1 < self.sent_ms

    async def _set(self, state: str) -> None:
        if state != self.state:
            self.state = state
            await self.emit({"type": "state", "state": state})

    # entry points -------------------------------------------------------------

    async def start(self) -> None:
        turn = self.dm.opening()
        await self.emit({"type": "transcript", "role": "agent", "text": turn.text, "turn": 0})
        await self._speak(turn.text)

    @property
    def over(self) -> bool:
        """The call was handed off or ended: no more turns, no more paid STT."""
        return self.dm.state.phase != "active"

    async def push_text(self, text: str) -> None:
        """Typed caller turn (text mode, no STT)."""
        if self.over:
            return
        await self._interrupt_if_speaking(text_mode=True)
        await self._respond(text=text, eot=None, t_eot=time.perf_counter(), stt_ms=0.0)

    async def push_audio(self, pcm: bytes) -> None:
        self._pending += pcm
        step = FRAME * 2
        while len(self._pending) >= step:
            chunk, self._pending = self._pending[:step], self._pending[step:]
            await self.push_frame(pcm_to_f32(chunk))

    async def push_frame(self, frame: F32) -> None:
        if self.over:
            return
        events = self.detector.push(frame, agent_speaking=self.agent_speaking)
        if self.detector.in_speech or any(e.kind == "barge_in" for e in events):
            if not self._buf:
                self._buf.extend(self._preroll)
            self._buf.append(frame)
        else:
            self._preroll.append(frame)
            self._preroll = self._preroll[-PREROLL_FRAMES:]
        for ev in events:
            await self._on_event(ev)
        if not self.realtime_playback and self.agent_speaking:
            # Virtual client: one frame of agent audio plays per frame of caller audio.
            self.played_ms = min(self.sent_ms, self.played_ms + FRAME_MS)
        if self.detector.now_ms % 100 == 0:
            await self.emit({"type": "level", "db": round(self.detector.vad.last_db, 1)})

    def playback(self, reply_id: int, played_ms: float) -> None:
        if reply_id == self.reply_id:
            self.played_ms = max(self.played_ms, played_ms)

    # events -------------------------------------------------------------------

    async def _on_event(self, ev: TurnEvent) -> None:
        if ev.kind == "speech_start":
            if self.state in ("listening", "idle"):
                await self._set("hearing")
        elif ev.kind == "barge_in":
            await self._barge_in(ev)
        elif ev.kind == "speculate":
            self._spec_frames = len(self._buf)
            audio = self._audio()
            self._spec_task = asyncio.create_task(self._transcribe(audio))
            self._spec_task.add_done_callback(_log_failure)
        elif ev.kind == "resume":
            if self._spec_task:
                self._spec_task.cancel()
            self._spec_task = None
        elif ev.kind == "end_of_turn":
            audio_frames = list(self._buf)
            self._buf = []
            spec = self._spec_task if self._spec_frames and self._spec_task else None
            self._spec_task = None
            self._spec_frames = 0
            t_eot = time.perf_counter()
            self._turn_task = asyncio.create_task(self._audio_turn(audio_frames, spec, ev, t_eot))
            self._turn_task.add_done_callback(_log_failure)

    def _incomplete_verdict(self) -> bool | None:
        task = self._spec_task
        if task is None:
            return False
        if not task.done():
            return None
        if task.cancelled() or task.exception() is not None:
            return False
        return looks_unfinished(task.result())

    def _audio(self) -> bytes:
        if not self._buf:
            return b""
        return f32_to_pcm(np.concatenate(self._buf))

    async def _transcribe(self, pcm: bytes) -> str:
        t = await self.stt.transcribe(pcm, IN_RATE)
        return t.text

    # turns --------------------------------------------------------------------

    async def _audio_turn(
        self, frames: list[F32], spec: asyncio.Task[str] | None, ev: TurnEvent, t_eot: float
    ) -> None:
        if self.over:  # the call ended while this turn was being cut
            return
        pcm = f32_to_pcm(np.concatenate(frames)) if frames else b""
        await self._set("thinking")
        text: str | None = None
        spec_hit = False
        t0 = time.perf_counter()
        try:
            if spec is not None:
                try:
                    text = await spec
                    spec_hit = True
                except (ProviderError, asyncio.CancelledError):
                    text = None
            if text is None:
                text = await self._transcribe(pcm)
            self.stt_failures = 0
        except ProviderError as exc:
            self.stt_failures += 1
            await self.emit({"type": "provider_error", "stage": "stt", "error": str(exc)[:160]})
            if self.stt_failures >= 2:
                turn = self.dm.handoff_now(R.SAFE_FALLBACK, "stt_failure")
                if turn is not None:
                    await self._deliver(turn, TurnTrace(self.turn_no + 1), t_eot)
            else:
                await self._speak(R.STT_FALLBACK)
            return
        stt_ms = round((time.perf_counter() - t0) * 1000, 1)
        if not text.strip():
            await self._set("listening")  # noise or a breath: no reply
            return
        consume = getattr(self.stt, "consume", None)
        if consume:
            consume()
        await self._respond(text=text, eot=ev, t_eot=t_eot, stt_ms=stt_ms, spec_hit=spec_hit)

    async def _respond(
        self,
        *,
        text: str,
        eot: TurnEvent | None,
        t_eot: float,
        stt_ms: float,
        spec_hit: bool = False,
    ) -> None:
        async with self.lock:
            if self.over:
                return
            self.turn_no += 1
            trace = TurnTrace(self.turn_no, stt_ms=stt_ms, spec_hit=spec_hit)
            if eot is not None:
                trace.eot_delay_ms = float(eot.at_ms - eot.speech_end_ms)
                trace.extended_wait = eot.extended
            await self.emit(
                {"type": "transcript", "role": "caller", "text": text, "turn": self.turn_no}
            )
            await self._set("thinking")
            task = asyncio.create_task(self.dm.handle(text))
            try:
                turn = await asyncio.wait_for(asyncio.shield(task), FILLER_AFTER_S)
            except TimeoutError:
                trace.filler = True
                await self._speak(R.FILLER)
                turn = await task
            await self._deliver(turn, trace, t_eot)

    def _cost_since_last(self) -> float:
        gate = getattr(self.stt, "gate", None)
        spent = float(getattr(gate, "spent_usd", 0.0))
        delta, self._cost_seen = spent - self._cost_seen, spent
        return round(delta, 6)

    async def _deliver(self, turn: AgentTurn, trace: TurnTrace, t_eot: float) -> None:
        trace.llm_ms = float(turn.ms.get("llm_ms", 0.0))
        trace.tool_ms = round(sum(e.ms for e in turn.tool_events), 2)
        trace.providers = {
            "stt": self.stt.name,
            "llm": str(turn.flags.get("understander", "")),
            "tts": self.tts.name,
        }
        for e in turn.tool_events:
            await self.emit(
                {
                    "type": "tool",
                    "turn": trace.turn,
                    "tool": e.tool,
                    "args": e.args,
                    "ok": e.ok,
                    "code": e.code,
                    "dry_run": e.dry_run,
                    "ms": e.ms,
                }
            )
        await self.emit(
            {
                "type": "transcript",
                "role": "agent",
                "text": turn.text,
                "turn": trace.turn,
                "asks": turn.asks,
                "nlu": turn.nlu,
                "flags": {k: v for k, v in turn.flags.items() if k != "handoff_summary"},
            }
        )
        first_byte = await self._speak(turn.text)
        if first_byte is not None:
            trace.tts_first_byte_ms = round((first_byte[1]) * 1000, 1)
            trace.total_ms = round((first_byte[0] - t_eot) * 1000, 1)
        trace.cost_usd = self._cost_since_last()
        self.traces.append(trace)
        await self.emit({"type": "latency", **trace.as_dict()})
        if turn.flags.get("handoff_summary"):
            await self.emit({"type": "handoff", "summary": turn.flags["handoff_summary"]})
        if self.dm.state.phase != "active":
            await self.emit(
                {"type": "ended", "phase": self.dm.state.phase, "summary": self.dm.summary()}
            )

    # speaking -----------------------------------------------------------------

    async def _speak(self, text: str) -> tuple[float, float] | None:
        """Stream TTS for one reply. Returns (time of first byte, TTS first byte latency)."""
        if self._speak_task and not self._speak_task.done():
            await self._speak_task  # replies never overlap
        self.reply_id += 1
        self.reply_text = text
        self.sent_ms = 0.0
        self.played_ms = 0.0
        result: list[tuple[float, float]] = []
        self._speak_task = asyncio.create_task(self._stream(text, self.reply_id, result))
        await self._set("speaking")
        with contextlib.suppress(asyncio.CancelledError):
            await self._speak_task
        return result[0] if result else None

    async def _stream(self, text: str, rid: int, result: list[tuple[float, float]]) -> None:
        self.reply_streaming = True
        t0 = time.perf_counter()
        seq = 0
        try:
            async for chunk in self.tts.stream(text):
                if not chunk.pcm:
                    continue
                now = time.perf_counter()
                if not result:
                    result.append((now, now - t0))
                    await self.emit(
                        {
                            "type": "reply",
                            "id": rid,
                            "text": text,
                            "provider": str(chunk.meta.get("provider", self.tts.name)),
                            "sample_rate": chunk.sample_rate,
                        }
                    )
                await self.emit_audio(audio_header(rid, seq) + chunk.pcm)
                seq += 1
                self.sent_ms += len(chunk.pcm) / 2 / chunk.sample_rate * 1000
        except ProviderError as exc:
            await self.emit({"type": "provider_error", "stage": "tts", "error": str(exc)[:160]})
        finally:
            self.reply_streaming = False
            await self.emit({"type": "reply_end", "id": rid, "ms": round(self.sent_ms)})
            if self.state == "speaking":
                await self._set("listening")

    async def wait_idle(self) -> None:
        """Let pending work finish. Virtual calls use it so provider time costs no audio time."""
        await asyncio.sleep(0)
        for t in (self._spec_task, self._turn_task, self._speak_task):
            if t and not t.done():
                with contextlib.suppress(asyncio.CancelledError, ProviderError):
                    await t

    async def _interrupt_if_speaking(self, *, text_mode: bool = False) -> None:
        if self.agent_speaking:
            await self._stop_reply(time.perf_counter(), text_mode=text_mode)

    async def _barge_in(self, ev: TurnEvent) -> None:
        if not self.agent_speaking:
            return
        t = time.perf_counter()
        info = await self._stop_reply(t)
        info.update({"detect_ms": self.detector.cfg.barge_in_ms, "at_ms": ev.at_ms})
        info["stop_ms"] = round(info["detect_ms"] + info["server_ms"], 1)
        self.barge_ins.append(info)
        await self.emit({"type": "barge_in", **info})
        await self._set("hearing")

    async def _stop_reply(self, t: float, *, text_mode: bool = False) -> dict[str, Any]:
        rid = self.reply_id
        if self._speak_task and not self._speak_task.done():
            self._speak_task.cancel()
        self.reply_streaming = False
        await self.emit({"type": "stop", "id": rid})
        played = self.played_ms
        total = max(self.sent_ms, 1.0)
        frac = min(1.0, played / total)
        heard = _cut(self.reply_text, frac)
        if not text_mode:
            # A typed caller has read the whole reply on screen; only speech cuts it short.
            self.dm.mark_interrupted(heard)
        self.sent_ms = self.played_ms = 0.0
        server_ms = round((time.perf_counter() - t) * 1000, 2)
        return {
            "id": rid,
            "heard_text": heard,
            "heard_fraction": round(frac, 3),
            "server_ms": server_ms,
            "text_mode": text_mode,
        }


def _cut(text: str, frac: float) -> str:
    """The part of a reply the caller heard, cut at a word boundary."""
    if frac >= 0.999:
        return text
    n = int(len(text) * frac)
    cut = text[:n]
    if " " in cut and n < len(text) and text[n] != " ":
        cut = cut.rsplit(" ", 1)[0]
    return cut.strip()
