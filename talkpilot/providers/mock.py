"""No key providers: replay STT for known synthetic clips, and a placeholder voice.

ReplaySTT does not recognise speech. It returns the stored transcript of a clip the
session injected itself (the simulated caller), or fails for anything else, which
exercises the STT fallback path.
"""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import AsyncIterator
from pathlib import Path

import numpy as np

from talkpilot.config import DATA
from talkpilot.providers.base import AudioChunk, ProviderError, Transcript
from talkpilot.realtime.audio import OUT_RATE, f32_to_pcm, read_wav, resample

PHRASES_DIR = DATA / "audio" / "phrases"


class ReplaySTT:
    name = "replay"

    def __init__(self) -> None:
        self.queue: list[str] = []

    def expect(self, text: str) -> None:
        self.queue.append(text)

    async def transcribe(
        self, pcm: bytes, sample_rate: int, *, hint: str | None = None
    ) -> Transcript:
        del pcm, sample_rate, hint
        t0 = time.perf_counter()
        if not self.queue:
            raise ProviderError(
                "replay STT has no transcript for this audio "
                "(no key: use typed or simulated caller input)"
            )
        return Transcript(self.queue[0], self.name, round((time.perf_counter() - t0) * 1000, 3))

    def consume(self) -> None:
        if self.queue:
            self.queue.pop(0)


def load_phrases(directory: Path = PHRASES_DIR) -> dict[str, bytes]:
    """Pre-generated agent phrases: text -> 24 kHz PCM."""
    out: dict[str, bytes] = {}
    manifest = directory / "manifest.json"
    if not manifest.exists():
        return out
    for item in json.loads(manifest.read_text(encoding="utf-8")):
        x, rate = read_wav(directory / item["file"])
        out[item["text"]] = f32_to_pcm(resample(x, rate, OUT_RATE))
    return out


class MockTTS:
    """Cached phrase audio when the text matches, a soft tone otherwise.

    The tone lasts as long as the sentence would take to say (about 70 ms per Bangla
    character), so turn taking and barge-in behave as with a real voice.
    """

    name = "mock"
    sample_rate = OUT_RATE

    def __init__(self, phrases: dict[str, bytes] | None = None, chunk_ms: int = 200) -> None:
        self.phrases = phrases if phrases is not None else load_phrases()
        self.chunk_ms = chunk_ms

    def duration_ms(self, text: str) -> int:
        return max(400, min(15_000, 70 * len(text)))

    async def stream(self, text: str) -> AsyncIterator[AudioChunk]:
        pcm = self.phrases.get(text)
        if pcm is None:
            n = int(OUT_RATE * self.duration_ms(text) / 1000)
            t = np.arange(n) / OUT_RATE
            syll = 0.5 + 0.5 * np.sin(2 * np.pi * 4.0 * t)  # four "syllables" a second
            x = (0.03 * syll * np.sin(2 * np.pi * 180.0 * t)).astype(np.float32)
            pcm = f32_to_pcm(x)
        step = OUT_RATE * 2 * self.chunk_ms // 1000
        for i in range(0, len(pcm), step):
            await asyncio.sleep(0)
            yield AudioChunk(pcm[i : i + step], OUT_RATE, text, final=i + step >= len(pcm))
