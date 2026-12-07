"""Provider interfaces. Real and mock providers implement the same protocols."""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from talkpilot.dialogue.types import DialogueState, Proposal
    from talkpilot.language.normalizer import NormalizedUtterance


class ProviderError(Exception):
    """A provider failed: timeout, HTTP error, bad output. The fallback chain catches it."""


@dataclass(slots=True)
class Usage:
    provider: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    audio_seconds: float = 0.0
    characters: int = 0
    cost_usd: float = 0.0


@dataclass(slots=True)
class Transcript:
    text: str
    provider: str
    ms: float
    usage: Usage | None = None
    confidence: float | None = None


@dataclass(slots=True)
class LLMResult:
    proposal: Proposal
    provider: str
    ms: float  # time to the complete function call; Gemini returns it in one piece
    usage: Usage | None = None


@dataclass(slots=True)
class AudioChunk:
    pcm: bytes  # 16 bit little endian mono
    sample_rate: int
    text: str = ""
    final: bool = False
    meta: dict[str, object] = field(default_factory=dict)


class STT(Protocol):
    name: str

    async def transcribe(
        self, pcm: bytes, sample_rate: int, *, hint: str | None = None
    ) -> Transcript: ...


class Understander(Protocol):
    name: str

    async def propose(self, nu: NormalizedUtterance, state: DialogueState) -> LLMResult: ...


class TTS(Protocol):
    name: str
    sample_rate: int

    def stream(self, text: str) -> AsyncIterator[AudioChunk]: ...
