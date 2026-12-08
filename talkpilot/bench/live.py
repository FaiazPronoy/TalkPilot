"""Live suite: real Gemini calls, saved so the numbers can be checked later.

Parts, each resumable and each under a spend cap:
  stt   every Tier A clip x model x condition (clean, pink noise at 10 dB SNR, phone band).
        Transcripts are appended to evidence/stt/transcripts.jsonl; a clip already in
        the file is not sent again.
  llm   a stratified subset of scenarios through the dialogue manager with a Gemini
        understander, with and without the Banglish language layer.
  tts   time to first audio and failures for each TTS model on fixed agent replies.
  e2e   STT then LLM then first TTS chunk, timed back to back on real clips. Turn
        detection is not included here; the real time suite measures it on its own.

Costs are estimates at the rates in talkpilot.observability.cost.
"""

from __future__ import annotations

import asyncio
import json
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np

from talkpilot.bench.runner import OUT_DIR, clip_audio, load_clips, meta, run_scenario, summarize
from talkpilot.bench.scenarios import Scenario, generate
from talkpilot.bench.speech import CACHE, summarize_cache
from talkpilot.config import BENCH_TODAY, settings
from talkpilot.dialogue.types import DialogueState
from talkpilot.language.normalizer import NormalizedUtterance, normalize, normalize_naive
from talkpilot.observability.cost import RATES_DATE
from talkpilot.providers.base import LLMResult, ProviderError, Usage
from talkpilot.providers.factory import LIVE_LLM, LIVE_STT, LIVE_TTS
from talkpilot.providers.gemini import GeminiSTT, GeminiTTS, GeminiUnderstander
from talkpilot.realtime.audio import IN_RATE, add_noise, f32_to_pcm, phone_band
from talkpilot.sim import demo_shop

CONDITIONS = ("clean", "noise_10db", "phone_band")
# A third, larger STT model. It took about 30 s per clip in our probe, so it runs on clean
# audio only; that limit is reported with the results.
STT_MODELS: list[tuple[str, tuple[str, ...]]] = [
    *((m, CONDITIONS) for m in LIVE_STT),
    ("gemini-3.5-flash", ("clean",)),
]
TTS_LINES = [
    "আপনার অর্ডার KT-10234 আজকে ডেলিভারির জন্য বের হয়েছে।",
    "ঠিক আছে, অর্ডারটা ক্যানসেল করার আগে একবার মিলিয়ে নিই। আপনি কি নিশ্চিত?",
    "আপনার নতুন ঠিকানা মিরপুর দশ, রোড তিন, বাসা বারো। ঠিক আছে?",
    "একটু ধরুন, আমি দেখছি।",
    "আমি একজন এআই সহকারী। আপনাকে একজন মানুষের কাছে দিচ্ছি।",
]


class Budget:
    def __init__(self, cap_usd: float) -> None:
        self.cap = cap_usd
        self.spent = 0.0
        self.by_part: dict[str, float] = defaultdict(float)

    def add(self, part: str, u: Usage | None) -> None:
        if u is not None:
            self.spent += u.cost_usd
            self.by_part[part] += u.cost_usd

    def ok(self) -> bool:
        return self.spent < self.cap


def condition_audio(x: np.ndarray, cond: str, seed: int) -> np.ndarray:
    if cond == "noise_10db":
        return add_noise(x, 10.0, np.random.default_rng(seed), kind="pink")
    if cond == "phone_band":
        return phone_band(x, IN_RATE)
    return x


def _cached() -> set[tuple[str, str, str]]:
    if not CACHE.exists():
        return set()
    rows = [json.loads(x) for x in CACHE.read_text(encoding="utf-8").splitlines() if x.strip()]
    return {(r["provider"], r["condition"], r["clip"]) for r in rows if not r.get("error")}


async def stt_part(
    key: str, models: list[tuple[str, tuple[str, ...]]], seed: int, budget: Budget, pace: float
) -> int:
    clips = load_clips()
    done = _cached()
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    sent = 0
    for model, conds in models:
        stt = GeminiSTT(key, model, timeout=60.0)
        for c in clips:
            x = clip_audio(c)
            for i, cond in enumerate(CONDITIONS):
                if cond not in conds:
                    continue
                if (stt.name, cond, c["id"]) in done:
                    continue
                if not budget.ok():
                    return sent
                pcm = f32_to_pcm(condition_audio(x, cond, seed + i))
                row: dict[str, Any] = {"provider": stt.name, "condition": cond, "clip": c["id"]}
                try:
                    t = await stt.transcribe(pcm, IN_RATE)
                    row.update({"hyp": t.text, "ms": round(t.ms, 1)})
                    budget.add("stt", t.usage)
                    if t.usage:
                        row["cost_usd"] = round(t.usage.cost_usd, 7)
                except ProviderError as exc:
                    row["error"] = str(exc)[:160]
                row["date"] = time.strftime("%Y-%m-%d %H:%M")
                with CACHE.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(row, ensure_ascii=False) + "\n")
                sent += 1
                await asyncio.sleep(pace)
    return sent


class Recording:
    """Wraps an understander to keep its usage and failures."""

    def __init__(self, inner: GeminiUnderstander, budget: Budget, pace: float) -> None:
        self.inner = inner
        self.name = inner.name
        self.budget = budget
        self.pace = pace
        self.calls = 0
        self.failures = 0
        self.rate_limited = 0
        self.reasons: dict[str, int] = defaultdict(int)
        self.ms: list[float] = []

    async def propose(self, nu: NormalizedUtterance, state: DialogueState) -> LLMResult:
        if not self.budget.ok():
            raise ProviderError("spend cap reached")
        self.calls += 1
        await asyncio.sleep(self.pace)
        try:
            try:
                res = await self.inner.propose(nu, state)
            except ProviderError as exc:
                if "429" not in str(exc):
                    raise
                # Rate limited: wait once so the score measures the model, not the quota.
                self.rate_limited += 1
                await asyncio.sleep(15)
                res = await self.inner.propose(nu, state)
        except ProviderError as exc:
            self.failures += 1
            self.reasons[str(exc).split(": ", 1)[-1][:60]] += 1
            raise
        self.ms.append(res.ms)
        self.budget.add("llm", res.usage)
        return res


def stratified(scenarios: list[Scenario], n: int) -> list[Scenario]:
    by: dict[str, list[Scenario]] = defaultdict(list)
    for s in scenarios:
        by[s.category].append(s)
    out: list[Scenario] = []
    i = 0
    while len(out) < n and any(i < len(v) for v in by.values()):
        for v in by.values():
            if i < len(v) and len(out) < n:
                out.append(v[i])
        i += 1
    return out


async def llm_part(
    key: str, models: list[str], seed: int, n: int, budget: Budget, pace: float
) -> dict[str, Any]:
    shop = demo_shop(BENCH_TODAY)
    picked = stratified(generate(shop.conn, BENCH_TODAY, seed=seed), n)
    out: dict[str, Any] = {"scenarios": [s.id for s in picked]}
    for model in models:
        for layer in (True, False):
            name = f"{model} {'with' if layer else 'without'} language layer"
            rec = Recording(
                GeminiUnderstander(key, model, timeout=15.0, use_layer=layer), budget, pace
            )
            norm = normalize if layer else normalize_naive
            results = []
            for sc in picked:
                if not budget.ok():
                    break
                results.append(await run_scenario(sc, rec, norm, seed))
            s = summarize(results) if results else {}
            s.update(
                {
                    "llm_calls": rec.calls,
                    "llm_failures": rec.failures,
                    "llm_failure_reasons": dict(rec.reasons),
                    "llm_rate_limited_then_retried": rec.rate_limited,
                    "llm_ms": _dist(rec.ms),
                    "scenarios_run": len(results),
                }
            )
            s["results"] = results
            out[name] = s
    return out


async def tts_part(key: str, models: list[str], budget: Budget, pace: float) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for model in models:
        tts = GeminiTTS(key, model)
        first: list[float] = []
        whole: list[float] = []
        fails: list[str] = []
        for line in TTS_LINES:
            if not budget.ok():
                break
            t0 = time.perf_counter()
            got = None
            try:
                async for ch in tts.stream(line):
                    if got is None and ch.pcm:
                        got = (time.perf_counter() - t0) * 1000
                first.append(got or 0.0)
                whole.append((time.perf_counter() - t0) * 1000)
                budget.add("tts", tts.last_usage)
            except ProviderError as exc:
                fails.append(str(exc)[:120])
            await asyncio.sleep(pace)
        await tts.http.aclose()
        out[model] = {
            "lines": len(TTS_LINES),
            "failures": len(fails),
            "failure_reasons": sorted(set(fails)),
            "first_audio_ms": _dist(first),
            "complete_ms": _dist(whole),
        }
    return out


async def e2e_part(key: str, n: int, budget: Budget, pace: float) -> dict[str, Any]:
    stt = GeminiSTT(key, LIVE_STT[0], timeout=20.0)
    und = GeminiUnderstander(key, LIVE_LLM[0])
    tts = GeminiTTS(key, LIVE_TTS[0])
    rows = []
    for c in load_clips()[:n]:
        if not budget.ok():
            break
        pcm = f32_to_pcm(clip_audio(c))
        row: dict[str, Any] = {"clip": c["id"]}
        try:
            t0 = time.perf_counter()
            tr = await stt.transcribe(pcm, IN_RATE)
            budget.add("e2e", tr.usage)
            row["stt_ms"] = round((time.perf_counter() - t0) * 1000, 1)
            t1 = time.perf_counter()
            res = await und.propose(normalize(tr.text), DialogueState(call_id="e2e"))
            budget.add("e2e", res.usage)
            row["llm_ms"] = round((time.perf_counter() - t1) * 1000, 1)
            t2 = time.perf_counter()
            async for ch in tts.stream("একটু ধরুন, আমি দেখছি।"):
                if ch.pcm:
                    row["tts_first_ms"] = round((time.perf_counter() - t2) * 1000, 1)
                    break
            budget.add("e2e", tts.last_usage)
            row["total_ms"] = round((time.perf_counter() - t0) * 1000, 1)
        except ProviderError as exc:
            row["error"] = str(exc)[:120]
        rows.append(row)
        await asyncio.sleep(pace)
    await tts.http.aclose()
    ok = [r for r in rows if "total_ms" in r]
    return {
        "turns": len(rows),
        "failures": len(rows) - len(ok),
        "stt_ms": _dist([r["stt_ms"] for r in ok]),
        "llm_ms": _dist([r["llm_ms"] for r in ok]),
        "tts_first_ms": _dist([r["tts_first_ms"] for r in ok]),
        "total_after_end_of_turn_ms": _dist([r["total_ms"] for r in ok]),
        "note": "Sequential STT, LLM and first TTS chunk after the caller stops. Add the "
        "end of turn delay from the real time suite for the full gap.",
        "rows": rows,
    }


def _dist(xs: list[float]) -> dict[str, float] | None:
    if not xs:
        return None
    a = np.array(xs)
    return {
        "n": len(xs),
        "p50": round(float(np.percentile(a, 50)), 1),
        "p90": round(float(np.percentile(a, 90)), 1),
        "max": round(float(a.max()), 1),
    }


async def _run(seed: int, limit: int, parts: list[str], cap: float, pace: float) -> dict[str, Any]:
    key = settings().gemini_key
    if not key:
        raise SystemExit("The live suite needs GEMINI_API_KEY in .env")
    budget = Budget(cap)
    summary: dict[str, Any] = {}
    t0 = time.perf_counter()
    if "stt" in parts:
        summary["stt_sent"] = await stt_part(key, STT_MODELS, seed, budget, pace)
        summary["speech"] = summarize_cache()
    if "llm" in parts:
        summary["llm"] = await llm_part(key, LIVE_LLM, seed, limit, budget, pace)
    if "tts" in parts:
        summary["tts"] = await tts_part(key, LIVE_TTS, budget, pace)
    if "e2e" in parts:
        summary["e2e"] = await e2e_part(key, min(limit, 10), budget, pace)
    summary["cost"] = {
        "estimated_usd": round(budget.spent, 5),
        "by_part": {k: round(v, 5) for k, v in budget.by_part.items()},
        "cap_usd": cap,
        "cap_reached": not budget.ok(),
        "rates_date": RATES_DATE,
        "note": "Estimate at list prices. A free tier key is billed nothing.",
    }
    summary["runtime_s"] = round(time.perf_counter() - t0, 1)
    return summary


def run_live(
    *,
    seed: int = 42,
    limit: int = 30,
    out: str | None = None,
    parts: list[str] | None = None,
    cap: float = 1.0,
    pace: float = 1.0,
) -> Path:
    parts = parts or ["stt", "llm", "tts", "e2e"]
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    summary = asyncio.run(_run(seed, limit, parts, cap, pace))
    data = {
        "meta": meta(
            "live",
            seed,
            {"stt": LIVE_STT, "llm": LIVE_LLM, "tts": LIVE_TTS, "parts": parts},
        ),
        "summary": summary,
    }
    path = Path(out) if out else OUT_DIR / f"live-seed{seed}-{time.strftime('%Y%m%d-%H%M')}.json"
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    from talkpilot.bench.report import write_markdown

    write_markdown(path)
    return path
