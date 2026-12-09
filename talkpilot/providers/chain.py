"""Automatic fallback across providers, with a time budget per attempt.

The last link of each chain never needs the network: the rule NLU for the LLM, and
cached phrases plus the placeholder voice for TTS. STT has no offline link, so its
chain ends in a ProviderError that the session turns into a spoken request to repeat.
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass, field

from talkpilot.dialogue.types import DialogueState
from talkpilot.language.normalizer import NormalizedUtterance
from talkpilot.providers.base import (
    STT,
    TTS,
    AudioChunk,
    LLMResult,
    ProviderError,
    Transcript,
    Understander,
    Usage,
)


async def close_links(links: Sequence[object]) -> None:
    """Close the HTTP clients of paid links. A call must not leave sockets open."""
    for link in links:
        fn = getattr(link, "aclose", None)
        if fn is not None:
            with contextlib.suppress(Exception):
                await fn()


@dataclass
class SpendGate:
    """Per call spend cap. Paid links are skipped once the call has spent its cap, so the
    call falls through to the offline links (rule NLU, cached phrases) or a handoff."""

    cap_usd: float = float("inf")
    spent_usd: float = 0.0

    def blocked(self, name: str) -> bool:
        return name.startswith("gemini") and self.spent_usd >= self.cap_usd

    def add(self, usage: Usage | None) -> None:
        if usage is not None:
            self.spent_usd += usage.cost_usd


CAP_MSG = "spend cap reached"


@dataclass
class FailureLog:
    events: list[dict[str, str]] = field(default_factory=list)

    def add(self, stage: str, provider: str, error: str) -> None:
        self.events.append({"stage": stage, "provider": provider, "error": error[:160]})


class STTChain:
    def __init__(
        self,
        links: Sequence[STT],
        timeout_s: float = 8.0,
        log: FailureLog | None = None,
        gate: SpendGate | None = None,
    ) -> None:
        self.links = list(links)
        self.timeout_s = timeout_s
        self.log = log or FailureLog()
        self.gate = gate or SpendGate()
        self.name = "+".join(link.name for link in self.links)

    async def transcribe(
        self, pcm: bytes, sample_rate: int, *, hint: str | None = None
    ) -> Transcript:
        for link in self.links:
            if self.gate.blocked(link.name):
                self.log.add("stt", link.name, CAP_MSG)
                continue
            try:
                t = await asyncio.wait_for(
                    link.transcribe(pcm, sample_rate, hint=hint), self.timeout_s
                )
                self.gate.add(t.usage)
                return t
            except (ProviderError, TimeoutError) as exc:
                self.log.add("stt", link.name, str(exc) or "timeout")
        raise ProviderError(
            CAP_MSG if self.gate.spent_usd >= self.gate.cap_usd else "all STT providers failed"
        )

    async def aclose(self) -> None:
        await close_links(self.links)

    def consume(self) -> None:
        """A turn used its transcript: replay links move to the next clip."""
        for link in self.links:
            fn = getattr(link, "consume", None)
            if fn:
                fn()


class LLMChain:
    def __init__(
        self,
        links: Sequence[Understander],
        timeout_s: float = 6.0,
        log: FailureLog | None = None,
        gate: SpendGate | None = None,
    ) -> None:
        self.links = list(links)
        self.timeout_s = timeout_s
        self.log = log or FailureLog()
        self.gate = gate or SpendGate()
        self.name = "+".join(link.name for link in self.links)

    async def aclose(self) -> None:
        await close_links(self.links)

    async def propose(self, nu: NormalizedUtterance, state: DialogueState) -> LLMResult:
        for link in self.links:
            if self.gate.blocked(link.name):
                self.log.add("llm", link.name, CAP_MSG)
                continue
            try:
                res = await asyncio.wait_for(link.propose(nu, state), self.timeout_s)
                self.gate.add(res.usage)
                return res
            except (ProviderError, TimeoutError) as exc:
                self.log.add("llm", link.name, str(exc) or "timeout")
        raise ProviderError("all LLM providers failed")


class TTSChain:
    """Falls through on failure before the first chunk. After audio has started, a failure
    ends that reply early rather than restarting it in another voice."""

    def __init__(
        self,
        links: Sequence[TTS],
        first_chunk_timeout_s: float = 4.0,
        log: FailureLog | None = None,
        gate: SpendGate | None = None,
    ) -> None:
        self.links = list(links)
        self.timeout_s = first_chunk_timeout_s
        self.log = log or FailureLog()
        self.gate = gate or SpendGate()
        self.name = "+".join(link.name for link in self.links)
        self.sample_rate = self.links[-1].sample_rate
        self.last_provider = ""

    async def aclose(self) -> None:
        await close_links(self.links)

    async def stream(self, text: str) -> AsyncIterator[AudioChunk]:
        for link in self.links:
            if self.gate.blocked(link.name):
                self.log.add("tts", link.name, CAP_MSG)
                continue
            it = link.stream(text).__aiter__()
            try:
                first = await asyncio.wait_for(it.__anext__(), self.timeout_s)
            except (ProviderError, TimeoutError, StopAsyncIteration) as exc:
                self.log.add("tts", link.name, str(exc) or "timeout")
                continue
            self.last_provider = link.name
            first.meta["provider"] = link.name
            yield first
            try:
                async for chunk in it:
                    chunk.meta["provider"] = link.name
                    yield chunk
            except ProviderError as exc:
                self.log.add("tts", link.name, f"mid stream: {exc}")
                yield AudioChunk(b"", link.sample_rate, text, final=True)
            finally:
                self.gate.add(getattr(link, "last_usage", None))
            return
        raise ProviderError("all TTS providers failed")
