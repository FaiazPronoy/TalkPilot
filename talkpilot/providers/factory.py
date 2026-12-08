"""Build provider chains for a call."""

from __future__ import annotations

from dataclasses import dataclass

from talkpilot.config import Settings
from talkpilot.providers.base import STT
from talkpilot.providers.chain import FailureLog, LLMChain, STTChain, TTSChain
from talkpilot.providers.mock import MockTTS, ReplaySTT
from talkpilot.providers.rule_nlu import RuleNLU

LIVE_STT = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]
LIVE_LLM = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]
LIVE_TTS = ["gemini-3.8-flash-lite-tts", "gemini-3.1-flash-tts-preview"]


@dataclass
class Providers:
    stt: STTChain
    llm: LLMChain
    tts: TTSChain
    replay: ReplaySTT
    log: FailureLog
    live: bool


def build(s: Settings, *, live: bool, phrases: dict[str, bytes] | None = None) -> Providers:
    log = FailureLog()
    replay = ReplaySTT()
    mock_tts = MockTTS(phrases)
    if live and s.gemini_key:
        from talkpilot.providers.gemini import GeminiSTT, GeminiTTS, GeminiUnderstander

        key = s.gemini_key
        stt_links: list[STT] = [GeminiSTT(key, m) for m in LIVE_STT]
        return Providers(
            STTChain(stt_links, log=log),
            LLMChain([*(GeminiUnderstander(key, m) for m in LIVE_LLM), RuleNLU()], log=log),
            TTSChain([*(GeminiTTS(key, m) for m in LIVE_TTS), mock_tts], log=log),
            replay,
            log,
            True,
        )
    return Providers(
        STTChain([replay], log=log),
        LLMChain([RuleNLU()], log=log),
        TTSChain([mock_tts], log=log),
        replay,
        log,
        False,
    )
