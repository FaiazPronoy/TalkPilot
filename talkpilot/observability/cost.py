"""Price table used for cost estimates.

Source: ai.google.dev/gemini-api/docs/pricing and cloud.google.com/text-to-speech/pricing,
read 8 Dec 2026. The page snippets we could read listed Gemini 2.5 Flash paid rates and
Gemini 2.5 Flash-Lite TTS rates; 3.x rates were not visible. Every cost TalkPilot reports is
therefore an ESTIMATE at these rates, and is labelled so. If the key runs on the free
tier, the real bill is zero; the estimate shows what a paid deployment would pay.
"""

from __future__ import annotations

from talkpilot.providers.base import Usage

RATES_DATE = "2026-12-08"
# USD per 1M tokens: (text input, audio input, output)
LLM_RATES: dict[str, tuple[float, float, float]] = {
    "default": (0.30, 1.00, 2.50),
}
# USD per 1M tokens: (text input, audio output)
TTS_RATES: dict[str, tuple[float, float]] = {
    "default": (0.50, 10.00),
}


def llm_cost(model: str, text_in: int, audio_in: int, out: int) -> float:
    t, a, o = LLM_RATES.get(model, LLM_RATES["default"])
    return (text_in * t + audio_in * a + out * o) / 1_000_000


def tts_cost(model: str, text_in: int, audio_out: int) -> float:
    t, o = TTS_RATES.get(model, TTS_RATES["default"])
    return (text_in * t + audio_out * o) / 1_000_000


def total(usages: list[Usage]) -> float:
    return round(sum(u.cost_usd for u in usages), 6)
