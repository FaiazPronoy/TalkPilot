"""Generate Tier A synthetic audio and cached agent phrases with Gemini TTS.

Output (16 kHz mono WAV, all synthetic):
  data/audio/tierA/<id>.wav and manifest.jsonl
  data/audio/phrases/<n>.wav and manifest.json
Existing files are kept, so a rerun only fills gaps.
"""

from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path
from typing import Any

import numpy as np

from talkpilot.bench.corpus import TTS_STYLE, Utterance, build, demo_script
from talkpilot.config import BENCH_TODAY, DATA, settings
from talkpilot.dialogue import replies as R
from talkpilot.providers.base import ProviderError
from talkpilot.realtime.audio import IN_RATE, OUT_RATE, pcm_to_f32, resample, write_wav
from talkpilot.sim import demo_shop
from talkpilot.tools.seed import POLICIES

TIER_A = DATA / "audio" / "tierA"
PHRASES = DATA / "audio" / "phrases"
MODELS = [
    "gemini-3.8-flash-lite-tts",
    "gemini-3.1-flash-tts-preview",
    "gemini-2.5-flash-preview-tts",
]
PACE_S = 6.0  # stay under per minute quotas


def phrase_texts() -> list[str]:
    texts = [
        f"{R.GREETING} {R.STORAGE_NOTICE_OFF}",
        f"{R.GREETING} {R.STORAGE_NOTICE_ON}",
        R.FILLER,
        R.SAFE_FALLBACK,
        R.STT_FALLBACK,
        R.BYE,
        R.ASK_PHONE,
        R.ASK_ORDER_FOR_VERIFY,
        R.ASK_INTENT,
        R.ASK_ADDRESS,
        R.UNCLEAR,
        R.TIME_LIMIT,
    ]
    texts += [f"{text} {R.ANYTHING_ELSE}" for text, _ in POLICIES.values()]
    return texts


async def _synth(key: str, text: str, voice: str, style: bool) -> tuple[np.ndarray, str]:
    """Synthesize with the first model that has quota. Returns audio and the model used."""
    from talkpilot.providers.gemini import GeminiTTS

    for attempt in range(6):
        for model in MODELS:
            tts = GeminiTTS(key, model, voice=voice, timeout=90)
            try:
                chunks = [c.pcm async for c in tts.stream((TTS_STYLE if style else "") + text)]
            except ProviderError as exc:
                print(f"  {model}: {exc}")
                continue
            pcm = b"".join(chunks)
            if pcm:
                return resample(pcm_to_f32(pcm), OUT_RATE, IN_RATE), model
        wait = 20 * (attempt + 1)
        print(f"  all TTS models refused, waiting {wait}s")
        await asyncio.sleep(wait)
    raise ProviderError("TTS failed after retries")


async def _run(count: int, seed: int) -> None:
    key = settings().gemini_key
    if not key:
        raise SystemExit(
            "GEMINI_API_KEY is not set; Tier A audio needs it once. Clips in git are reused."
        )
    shop = demo_shop(BENCH_TODAY)
    TIER_A.mkdir(parents=True, exist_ok=True)
    PHRASES.mkdir(parents=True, exist_ok=True)
    items: list[Utterance] = build(shop, seed=seed, n=count) + demo_script(shop)
    manifest: list[dict[str, Any]] = []
    old = TIER_A / "manifest.jsonl"
    used = {}
    if old.exists():
        for line in old.read_text(encoding="utf-8").splitlines():
            if line.strip():
                m = json.loads(line)
                used[m["id"]] = m.get("tts_model", "")

    def save() -> None:
        lines = [json.dumps(m, ensure_ascii=False) for m in manifest]
        (TIER_A / "manifest.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")

    stopped = ""
    for u in items:
        path = TIER_A / f"{u.id}.wav"
        model = used.get(u.id, "")
        if not path.exists():
            if stopped:
                continue
            t0 = time.perf_counter()
            try:
                x, model = await _synth(key, u.text, u.voice, style=True)
            except ProviderError as exc:
                stopped = str(exc)
                print(f"stopping: {exc}; the manifest lists the clips made so far")
                continue
            write_wav(path, x, IN_RATE)
            print(f"{u.id} {x.size / IN_RATE:.1f}s by {model} in {time.perf_counter() - t0:.1f}s")
            await asyncio.sleep(PACE_S)
        d = u.as_dict()
        d.update({"file": path.name, "tts_model": model or "unknown", "seed": seed})
        manifest.append(d)
        save()
    save()
    pman = []
    for i, text in enumerate(phrase_texts()):
        path = PHRASES / f"p{i:02d}.wav"
        model = MODELS[0]
        if not path.exists():
            if stopped:
                continue
            try:
                x, model = await _synth(key, text, "Kore", style=False)
            except ProviderError as exc:
                stopped = str(exc)
                continue
            write_wav(path, x, IN_RATE)
            print(f"phrase {i} {x.size / IN_RATE:.1f}s by {model}")
            await asyncio.sleep(PACE_S)
        pman.append(
            {
                "file": path.name,
                "text": text,
                "voice": "Kore",
                "tts_model": model,
                "synthetic": True,
            }
        )
    (PHRASES / "manifest.json").write_text(
        json.dumps(pman, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    print(f"done: {len(manifest)} clips, {len(pman)} phrases")


def generate(count: int = 60, seed: int = 42) -> None:
    asyncio.run(_run(count, seed))


def clip_path(name: str) -> Path:
    return TIER_A / name
