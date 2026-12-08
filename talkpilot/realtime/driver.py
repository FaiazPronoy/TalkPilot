"""Virtual call driver: feeds audio through a CallSession on audio time, with a simulated
client that plays agent audio one frame per caller frame. Used by tests and TalkPilotBench."""

from __future__ import annotations

from datetime import date
from typing import Any

import numpy as np

from talkpilot.dialogue.manager import DialogueManager
from talkpilot.providers.base import STT, TTS, Understander
from talkpilot.realtime.audio import F32, FRAME, IN_RATE, silence
from talkpilot.realtime.session import CallSession
from talkpilot.realtime.vad import TurnConfig
from talkpilot.tools.shop import Shop


def speechlike(ms: int, rng: np.random.Generator, level_db: float = -20.0) -> F32:
    """Noise shaped like speech: 4 to 6 syllables a second with gaps under 150 ms."""
    n = int(IN_RATE * ms / 1000)
    t = np.arange(n) / IN_RATE
    rate = rng.uniform(4.0, 6.0)
    env = np.clip(np.sin(2 * np.pi * rate * t) * 1.3 + 0.5, 0.15, 1.0)
    raw = rng.standard_normal(n).astype(np.float32)
    smooth = np.convolve(raw, np.ones(6, dtype=np.float32) / 6, mode="same")
    scaled = smooth / (np.sqrt(np.mean(smooth**2)) + 1e-9) * (10 ** (level_db / 20))
    return (scaled * env).astype(np.float32)


class VirtualCall:
    def __init__(
        self,
        shop: Shop,
        understander: Understander,
        stt: STT,
        tts: TTS,
        *,
        today: date,
        call_id: str = "virtual",
        turn_cfg: TurnConfig | None = None,
        noise_db: float = -70.0,
        seed: int = 0,
    ) -> None:
        self.events: list[dict[str, Any]] = []
        self.audio_bytes = 0
        self.dm = DialogueManager(shop, understander, call_id=call_id, today=today)
        self.session = CallSession(
            self.dm,
            stt,
            tts,
            self._emit,
            self._emit_audio,
            turn_cfg=turn_cfg,
            realtime_playback=False,
        )
        self.rng = np.random.default_rng(seed)
        self.noise_db = noise_db

    async def _emit(self, ev: dict[str, Any]) -> None:
        self.events.append(ev)

    async def _emit_audio(self, b: bytes) -> None:
        self.audio_bytes += len(b) - 8

    def floor(self, ms: int) -> F32:
        n = int(IN_RATE * ms / 1000)
        return (self.rng.standard_normal(n) * 10 ** (self.noise_db / 20)).astype(np.float32)

    async def feed(self, x: F32, *, settle: bool = True) -> None:
        """Push audio frame by frame; after each frame let pending turn work finish."""
        x = x.astype(np.float32)
        for i in range(0, x.size - FRAME + 1, FRAME):
            await self.session.push_frame(x[i : i + FRAME])
            if settle:
                await self.session.wait_idle()

    async def quiet(self, ms: int) -> None:
        await self.feed(self.floor(ms))

    async def until_agent_done(self, max_ms: int = 30_000) -> None:
        waited = 0
        while self.session.agent_speaking and waited < max_ms:
            await self.quiet(100)
            waited += 100

    def of(self, kind: str) -> list[dict[str, Any]]:
        return [e for e in self.events if e.get("type") == kind]


__all__ = ["VirtualCall", "silence", "speechlike"]
