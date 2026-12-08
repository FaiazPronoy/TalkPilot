"""Spend caps, provider failures and limits."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

import pytest

from talkpilot.dialogue.types import DialogueState
from talkpilot.language.normalizer import NormalizedUtterance, normalize
from talkpilot.providers.base import AudioChunk, LLMResult, ProviderError, Transcript, Usage
from talkpilot.providers.chain import CAP_MSG, LLMChain, SpendGate, STTChain, TTSChain
from talkpilot.providers.mock import MockTTS
from talkpilot.providers.rule_nlu import RuleNLU
from talkpilot.safety.guards import RateLimiter, SpendMeter


def _usage(usd: float) -> Usage:
    return Usage("gemini", "fake", cost_usd=usd)


class PaidLLM:
    name = "gemini:fake-llm"

    def __init__(self, usd: float = 0.02) -> None:
        self.usd = usd
        self.calls = 0

    async def propose(self, nu: NormalizedUtterance, state: DialogueState) -> LLMResult:
        self.calls += 1
        res = await RuleNLU().propose(nu, state)
        return LLMResult(res.proposal, self.name, 1.0, _usage(self.usd))


class SlowLLM:
    name = "gemini:slow"

    async def propose(self, nu: NormalizedUtterance, state: DialogueState) -> LLMResult:
        await asyncio.sleep(5)
        raise AssertionError("not reached")


class BrokenLLM:
    name = "gemini:broken"

    async def propose(self, nu: NormalizedUtterance, state: DialogueState) -> LLMResult:
        raise ProviderError("HTTP 503")


class PaidSTT:
    name = "gemini:fake-stt"

    def __init__(self, usd: float) -> None:
        self.usd = usd

    async def transcribe(
        self, pcm: bytes, sample_rate: int, *, hint: str | None = None
    ) -> Transcript:
        return Transcript("হ্যাঁ", self.name, 1.0, _usage(self.usd))


class PaidTTS:
    name = "gemini:fake-tts"
    sample_rate = 24000

    def __init__(self, usd: float) -> None:
        self.usd = usd
        self.last_usage: Usage | None = None

    async def stream(self, text: str) -> AsyncIterator[AudioChunk]:
        self.last_usage = _usage(self.usd)
        yield AudioChunk(b"\x00\x00" * 240, 24000, text)


class DeadTTS:
    name = "gemini:dead"
    sample_rate = 24000

    async def stream(self, text: str) -> AsyncIterator[AudioChunk]:
        raise ProviderError("HTTP 429")
        yield AudioChunk(b"", 24000)  # pragma: no cover


def _nu() -> NormalizedUtterance:
    return normalize("order cancel korte chai")


async def test_llm_chain_counts_spend_and_stops_paid_links_at_the_cap() -> None:
    gate = SpendGate(cap_usd=0.05)
    paid = PaidLLM(0.02)
    chain = LLMChain([paid, RuleNLU()], gate=gate)
    providers = [(await chain.propose(_nu(), DialogueState("c"))).provider for _ in range(5)]
    assert paid.calls == 3  # 0.00, 0.02, 0.04 are under the cap; 0.06 is not
    assert providers[:3] == [paid.name] * 3
    assert providers[3:] == ["rule", "rule"]
    assert gate.spent_usd == pytest.approx(0.06)
    assert any(e["error"] == CAP_MSG for e in chain.log.events)


async def test_llm_chain_falls_through_on_errors_and_timeouts() -> None:
    chain = LLMChain([BrokenLLM(), SlowLLM(), RuleNLU()], timeout_s=0.05)
    res = await chain.propose(_nu(), DialogueState("c"))
    assert res.provider != "gemini:broken"
    errors = [e["error"] for e in chain.log.events]
    assert errors == ["HTTP 503", "timeout"]


async def test_stt_chain_reports_the_cap_when_every_link_is_paid() -> None:
    gate = SpendGate(cap_usd=0.01)
    chain = STTChain([PaidSTT(0.02)], gate=gate)
    assert (await chain.transcribe(b"\x00\x00", 16000)).text == "হ্যাঁ"
    with pytest.raises(ProviderError, match=CAP_MSG):
        await chain.transcribe(b"\x00\x00", 16000)


async def test_tts_chain_moves_to_the_offline_voice_after_the_cap() -> None:
    gate = SpendGate(cap_usd=0.01)
    paid = PaidTTS(0.02)
    chain = TTSChain([paid, MockTTS({})], gate=gate)
    _ = [c async for c in chain.stream("একটু ধরুন")]
    assert chain.last_provider == paid.name
    assert gate.spent_usd == pytest.approx(0.02)
    _ = [c async for c in chain.stream("একটু ধরুন")]
    assert chain.last_provider != paid.name


async def test_tts_chain_survives_a_rate_limited_voice() -> None:
    chain = TTSChain([DeadTTS(), MockTTS({})])
    chunks = [c async for c in chain.stream("ঠিক আছে")]
    assert any(c.pcm for c in chunks)
    assert chain.log.events[0]["error"] == "HTTP 429"


def test_offline_links_are_never_blocked_by_the_cap() -> None:
    gate = SpendGate(cap_usd=0.0)
    assert gate.blocked("gemini:x")
    assert not gate.blocked("rule")
    assert not gate.blocked("mock")


def test_daily_spend_meter_and_rate_limiter() -> None:
    meter = SpendMeter(per_call_cap=0.05, per_day_cap=0.10)
    assert meter.can_spend(0.0)
    meter.add(0.10)
    assert not meter.can_spend(0.0)
    now = [0.0]
    rl = RateLimiter(2, 60, clock=lambda: now[0])
    assert rl.allow("a") and rl.allow("a")
    assert not rl.allow("a")
    assert rl.allow("b")
    now[0] = 61
    assert rl.allow("a")
