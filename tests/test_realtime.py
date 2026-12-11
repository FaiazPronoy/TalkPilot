"""Turn taking, barge-in and fallback, on audio time with synthetic signals."""

from __future__ import annotations

from collections.abc import AsyncIterator

import numpy as np
import pytest
from conftest import TODAY, customer

from talkpilot.providers.base import AudioChunk, ProviderError, Transcript
from talkpilot.providers.chain import LLMChain, STTChain, TTSChain
from talkpilot.providers.mock import MockTTS, ReplaySTT
from talkpilot.providers.rule_nlu import RuleNLU
from talkpilot.realtime.audio import F32
from talkpilot.realtime.driver import VirtualCall, speechlike
from talkpilot.realtime.vad import TurnDetector
from talkpilot.tools.shop import Shop

RNG = np.random.default_rng(7)


def floor(ms: int) -> F32:
    return (RNG.standard_normal(int(16 * ms)) * 10 ** (-70 / 20)).astype(np.float32)


def run(det: TurnDetector, x: F32, agent: bool = False) -> list[tuple[str, int]]:
    out = []
    for i in range(0, x.size - 320 + 1, 320):
        out += [(e.kind, e.at_ms) for e in det.push(x[i : i + 320], agent_speaking=agent)]
    return out


def test_end_of_turn_after_700_ms() -> None:
    det = TurnDetector()
    ev = run(det, np.concatenate([floor(500), speechlike(1500, RNG), floor(1500)]))
    kinds = [k for k, _ in ev]
    assert kinds.count("end_of_turn") == 1
    eot = next(at for k, at in ev if k == "end_of_turn")
    assert 2000 + 680 <= eot <= 2000 + 760


def test_short_pause_does_not_cut_the_caller_off() -> None:
    det = TurnDetector()
    x = np.concatenate(
        [floor(300), speechlike(1200, RNG), floor(500), speechlike(1000, RNG), floor(1200)]
    )
    kinds = [k for k, _ in run(det, x)]
    assert kinds.count("end_of_turn") == 1


def test_unfinished_words_extend_the_wait() -> None:
    det = TurnDetector()
    det.incomplete = lambda: True
    ev = run(det, np.concatenate([floor(200), speechlike(1000, RNG), floor(2000)]))
    eot = next(at for k, at in ev if k == "end_of_turn")
    assert eot - 1200 >= 1280


def test_barge_in_after_300_ms_of_speech() -> None:
    det = TurnDetector()
    ev = run(det, np.concatenate([floor(400), speechlike(600, RNG)]), agent=True)
    b = [at for k, at in ev if k == "barge_in"]
    assert b and 400 + 300 <= b[0] <= 400 + 400


def test_cough_does_not_interrupt() -> None:
    det = TurnDetector()
    cough = speechlike(120, RNG, level_db=-12)
    ev = run(det, np.concatenate([floor(400), cough, floor(400), cough, floor(400)]), agent=True)
    assert not [k for k, _ in ev if k == "barge_in"]


def test_echo_leak_does_not_interrupt() -> None:
    """Agent audio leaking into the mic 30 dB down must not count as the caller."""
    det = TurnDetector()
    run(det, floor(500))
    echo = speechlike(2000, RNG, level_db=-52)
    ev = run(det, echo, agent=True)
    assert not [k for k, _ in ev if k == "barge_in"]


def vc(shop: Shop, stt: object = None, tts: object = None) -> VirtualCall:
    return VirtualCall(
        shop,
        LLMChain([RuleNLU()]),
        stt or STTChain([ReplaySTT()]),
        tts or TTSChain([MockTTS({})]),
        today=TODAY,
        seed=3,
    )


async def say(call: VirtualCall, text: str, ms: int = 1500) -> None:
    replay = call.session.stt.links[0]  # type: ignore[attr-defined]
    replay.expect(text)
    await call.feed(speechlike(ms, call.rng))
    await call.quiet(1000)


async def test_voice_flow_cancels_after_spoken_yes(shop: Shop) -> None:
    c = customer(shop, "placed")
    call = vc(shop)
    await call.session.start()
    await call.until_agent_done()
    for line in ["order cancel korbo", c["phone"], c["order_id"]]:
        await say(call, line)
        await call.until_agent_done()
    await say(call, "ha")
    tools = [(e["tool"], e["dry_run"]) for e in call.of("tool")]
    assert ("cancel_order", False) in tools
    lat = call.of("latency")
    assert len(lat) == 4 and all(t["eot_delay_ms"] >= 680 for t in lat)
    assert all(t["total_ms"] > 0 for t in lat)


async def test_barge_in_stops_audio_and_records_heard_text(shop: Shop) -> None:
    call = vc(shop)
    await call.session.start()
    await call.quiet(1000)  # one second of the greeting plays
    await call.feed(speechlike(500, call.rng))
    b = call.of("barge_in")
    assert b, "no barge-in"
    assert b[0]["stop_ms"] <= 400
    assert 0 < b[0]["heard_fraction"] < 1
    assert call.of("stop")
    assert "[interrupted]" in call.dm.state.history[0][1]


async def test_yes_to_an_interrupted_read_back_reads_it_again(shop: Shop) -> None:
    c = customer(shop, "placed")
    call = vc(shop)
    await call.session.start()
    await call.until_agent_done()
    for line in ["cancel korbo", c["phone"]]:
        await say(call, line)
        await call.until_agent_done()
    await say(call, c["order_id"])  # agent starts the read back
    await call.quiet(400)
    call.session.stt.links[0].expect("ha ha")  # type: ignore[attr-defined]
    await call.feed(speechlike(900, call.rng))  # caller talks over it
    await call.quiet(1000)
    executed = [e for e in call.of("tool") if e["tool"] == "cancel_order" and not e["dry_run"]]
    assert executed == []
    assert call.dm.state.pending is not None


class Dead:
    name = "dead"

    async def transcribe(self, pcm: bytes, rate: int, *, hint: str | None = None) -> Transcript:
        raise ProviderError("down")


class DeadTTS:
    name = "dead-tts"
    sample_rate = 24000

    async def stream(self, text: str) -> AsyncIterator[AudioChunk]:
        raise ProviderError("down")
        yield AudioChunk(b"", 24000)  # pragma: no cover


async def test_stt_failure_speaks_then_hands_off(shop: Shop) -> None:
    call = vc(shop, stt=STTChain([Dead(), Dead()]))
    await call.session.start()
    await call.until_agent_done()
    for _ in range(2):
        await call.feed(speechlike(1000, call.rng))
        await call.quiet(1000)
        await call.until_agent_done()
    replies = [e["text"] for e in call.of("reply")]
    assert any("শুনতে পাইনি" in t for t in replies)
    assert call.dm.state.phase == "handoff"
    assert call.audio_bytes > 0


async def test_tts_failure_falls_back_never_silent(shop: Shop) -> None:
    call = vc(shop, tts=TTSChain([DeadTTS(), MockTTS({})]))
    await call.session.start()
    rep = call.of("reply")
    assert rep and rep[0]["provider"] == "mock"
    assert call.audio_bytes > 0


@pytest.mark.parametrize("text", ["", "   "])
async def test_empty_transcript_gets_no_reply(shop: Shop, text: str) -> None:
    call = vc(shop)
    await call.session.start()
    await call.until_agent_done()
    n = len(call.of("reply"))
    await say(call, text)
    assert len(call.of("reply")) == n


async def test_a_call_that_was_handed_off_takes_no_more_turns(shop: Shop) -> None:
    call = vc(shop, stt=STTChain([Dead(), Dead()]))
    await call.session.start()
    await call.until_agent_done()
    for _ in range(4):  # two failures hand off; two more must not hand off again
        await call.feed(speechlike(1000, call.rng))
        await call.quiet(1000)
        await call.until_agent_done()
    assert call.dm.state.phase == "handoff"
    assert [e["tool"] for e in call.of("tool")].count("transfer_to_human") == 1
    assert len(call.of("handoff")) == 1
    replies_before = len(call.of("reply"))
    await call.session.push_text("amar order ta kothay")
    assert len(call.of("reply")) == replies_before
