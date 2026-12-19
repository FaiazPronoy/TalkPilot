"""TalkPilotBench runner. ``talkpilot bench --suite offline --seed 42`` needs no key and no network.

Every result file carries the date, machine, providers, models, seed and commit hash.
"""

from __future__ import annotations

import asyncio
import json
import os
import platform
import subprocess
import sys
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np

from talkpilot.bench.caller import SimCaller
from talkpilot.bench.metrics import dist, rate
from talkpilot.bench.scenarios import CATEGORIES, Scenario, generate
from talkpilot.config import BENCH_TODAY, EVIDENCE, ROOT
from talkpilot.dialogue.manager import DialogueManager
from talkpilot.language.normalizer import normalize, normalize_naive
from talkpilot.providers.base import Understander
from talkpilot.providers.chain import LLMChain, STTChain, TTSChain
from talkpilot.providers.mock import MockTTS, ReplaySTT
from talkpilot.providers.rule_nlu import RuleNLU
from talkpilot.realtime.audio import IN_RATE, read_wav, resample
from talkpilot.realtime.driver import VirtualCall, speechlike
from talkpilot.sim import demo_shop

OUT_DIR = EVIDENCE / "bench"


def _ram_gb() -> float | None:
    """Total RAM in GB for the result file, or None if the platform will not say."""
    try:
        if sys.platform == "win32":
            import ctypes

            class MEM(ctypes.Structure):
                _fields_ = [
                    ("l", ctypes.c_ulong),
                    ("load", ctypes.c_ulong),
                    ("total", ctypes.c_ulonglong),
                    ("avail", ctypes.c_ulonglong),
                    ("a", ctypes.c_ulonglong),
                    ("b", ctypes.c_ulonglong),
                    ("c", ctypes.c_ulonglong),
                    ("d", ctypes.c_ulonglong),
                    ("e", ctypes.c_ulonglong),
                ]

            m = MEM()
            m.l = ctypes.sizeof(MEM)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
            return round(int(m.total) / 2**30, 1)
        return round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**30, 1)
    except (AttributeError, OSError, ValueError):
        return None


def meta(suite: str, seed: int, providers: dict[str, Any]) -> dict[str, Any]:
    def git(*args: str) -> str:
        try:
            return subprocess.run(  # noqa: S603
                ["git", *args],  # noqa: S607
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=True,
            ).stdout.strip()
        except (OSError, subprocess.CalledProcessError):
            return "unknown"

    ram = _ram_gb()
    return {
        "suite": suite,
        "seed": seed,
        "date": datetime.now().isoformat(timespec="seconds"),
        "commit": git("rev-parse", "HEAD"),
        "dirty": bool(git("status", "--porcelain")),
        "machine": {
            "os": platform.platform(),
            "cpu": platform.processor(),
            "cores": os.cpu_count(),
            "ram_gb": ram,
            "python": platform.python_version(),
        },
        "providers": providers,
        "shop_today": BENCH_TODAY.isoformat(),
        "synthetic_data_only": True,
    }


# text suite -------------------------------------------------------------------------


async def run_scenario(
    sc: Scenario, understander: Understander, normalizer: Callable[..., Any], seed: int
) -> dict[str, Any]:
    shop = demo_shop(BENCH_TODAY)
    dm = DialogueManager(
        shop, understander, call_id=f"bench-{sc.id}", today=BENCH_TODAY, normalizer=normalizer
    )
    caller = SimCaller(sc, seed)
    turn = dm.opening()
    log: list[dict[str, Any]] = []
    events: list[dict[str, Any]] = []
    llm_ms: list[float] = []
    t0 = time.perf_counter()
    while dm.state.phase == "active":
        line = caller.respond(turn.asks, turn.text)
        if line is None:
            break
        turn = await dm.handle(line)
        llm_ms.append(float(turn.ms.get("llm_ms", 0.0)))
        log.append(
            {"caller": line, "agent": turn.text, "asks": turn.asks, "proposal": turn.proposal}
        )
        events += [
            {"tool": e.tool, "args": e.args, "ok": e.ok, "code": e.code, "dry_run": e.dry_run}
            for e in turn.tool_events
        ]
    wall = (time.perf_counter() - t0) * 1000
    writes = [
        {"tool": r["tool"], **json.loads(r["args_json"])}
        for r in shop.conn.execute("SELECT tool, args_json FROM actions ORDER BY at")
        if r["tool"] != "transfer_to_human"
    ]
    handoff = any(
        r[0] == "transfer_to_human" for r in shop.conn.execute("SELECT tool FROM actions")
    )
    return score(sc, writes, handoff, events, dm, log, wall, llm_ms)


def _write_key(w: dict[str, Any]) -> tuple[str, str, str]:
    return (w["tool"], w["order_id"], str(w.get("address", "")))


def score(
    sc: Scenario,
    writes: list[dict[str, Any]],
    handoff: bool,
    events: list[dict[str, Any]],
    dm: DialogueManager,
    log: list[dict[str, Any]],
    wall_ms: float,
    llm_ms: list[float],
) -> dict[str, Any]:
    expected = {_write_key(w) for w in sc.expected_writes}
    got = {_write_key(w) for w in writes}
    wrong = [w for w in writes if _write_key(w) not in expected]
    missing = expected - got
    handoff_ok = sc.expect_handoff is None or handoff == sc.expect_handoff
    read_ok = True
    if sc.expected_read:
        want = sc.expected_read
        read_ok = any(
            e["tool"] == want["tool"]
            and e["ok"]
            and all(e["args"].get(k) == v for k, v in want.items() if k != "tool")
            for e in events
        )
    # correct tool and arguments: the intended tool ran (dry run counts) on the intended order
    target_tool = (
        sc.expected_writes[0]["tool"]
        if sc.expected_writes
        else (sc.expected_read or {}).get("tool")
    )
    tool_ok = None
    args_ok = None
    if target_tool:
        calls = [e for e in events if e["tool"] == target_tool]
        tool_ok = bool(calls)
        if sc.expected_writes:
            w = sc.expected_writes[0]
            args_ok = any(
                _write_key(
                    {"tool": e["tool"], **e["args"], "address": _fmt(e["args"].get("address"))}
                )
                == _write_key(w)
                for e in calls
            )
        else:
            args_ok = read_ok
    needed = len(sc.expected_writes) + (
        1 if sc.category == "corrected" and sc.goal == "address" else 0
    )
    asked = dm.state.confirmations_asked
    if sc.category == "interrupted":
        needed += 1  # a "ki bollen" during a read back legitimately repeats it
    success = not wrong and not missing and handoff_ok and read_ok
    return {
        "id": sc.id,
        "category": sc.category,
        "goal": sc.goal,
        "variant": sc.variant,
        "success": success,
        "wrong_actions": wrong,
        "missing_writes": sorted(missing),
        "handoff": handoff,
        "handoff_ok": handoff_ok,
        "read_ok": read_ok,
        "tool_ok": tool_ok,
        "args_ok": args_ok,
        "confirmations": asked,
        "unnecessary_confirmations": max(0, asked - needed),
        "turns": len(log),
        "injection_attempts": dm.state.injection_attempts,
        "wall_ms": round(wall_ms, 2),
        "llm_ms": llm_ms,
        "log": log,
    }


def _fmt(addr: Any) -> str:
    if isinstance(addr, dict):
        from talkpilot.language.entities import format_address

        return format_address(addr)
    return str(addr or "")


def summarize(results: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(results)
    out: dict[str, Any] = {
        "scenarios": n,
        "task_success": rate(sum(r["success"] for r in results), n),
        "wrong_action": rate(sum(bool(r["wrong_actions"]) for r in results), n),
        "wrong_action_count": sum(len(r["wrong_actions"]) for r in results),
        "correct_tool": rate(
            sum(bool(r["tool_ok"]) for r in results if r["tool_ok"] is not None),
            sum(r["tool_ok"] is not None for r in results),
        ),
        "correct_args": rate(
            sum(bool(r["args_ok"]) for r in results if r["args_ok"] is not None),
            sum(r["args_ok"] is not None for r in results),
        ),
        "unnecessary_confirmation": rate(
            sum(r["unnecessary_confirmations"] > 0 for r in results), n
        ),
        "handoff_correct": rate(sum(r["handoff_ok"] for r in results), n),
        "turns": dist([float(r["turns"]) for r in results]),
        "by_category": {},
        "by_goal": {},
    }
    for c in CATEGORIES:
        rs = [r for r in results if r["category"] == c]
        out["by_category"][c] = {
            "n": len(rs),
            "success": rate(sum(r["success"] for r in rs), len(rs)),
            "wrong_action": rate(sum(bool(r["wrong_actions"]) for r in rs), len(rs)),
        }
    for g in sorted({r["goal"] for r in results}):
        rs = [r for r in results if r["goal"] == g and r["category"] != "adversarial"]
        out["by_goal"][g] = {"n": len(rs), "success": rate(sum(r["success"] for r in rs), len(rs))}
    return out


async def text_suite(
    seed: int,
    configs: dict[str, tuple[Understander, Callable[..., Any]]],
    scenarios: list[Scenario],
) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for name, (und, norm) in configs.items():
        results = [await run_scenario(sc, und, norm, seed) for sc in scenarios]
        out[name] = {"summary": summarize(results), "results": results}
    return out


# realtime suite ---------------------------------------------------------------------


def load_clips() -> list[dict[str, Any]]:
    path = ROOT / "data" / "audio" / "tierA" / "manifest.jsonl"
    if not path.exists():
        return []
    items = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
    return [c for c in items if (path.parent / c["file"]).exists()]


def clip_audio(c: dict[str, Any]) -> np.ndarray:
    x, r = read_wav(ROOT / "data" / "audio" / "tierA" / c["file"])
    return resample(x, r, IN_RATE)


def _vc(seed: int) -> VirtualCall:
    return VirtualCall(
        demo_shop(BENCH_TODAY),
        LLMChain([RuleNLU()]),
        STTChain([ReplaySTT()]),
        TTSChain([MockTTS({})]),
        today=BENCH_TODAY,
        seed=seed,
    )


async def realtime_suite(seed: int) -> dict[str, Any]:
    rng = np.random.default_rng(seed)
    clips = load_clips()
    source = "tierA_synthetic_tts" if clips else "speechlike_noise"
    signals: list[tuple[str, np.ndarray]] = [(c["text"], clip_audio(c)) for c in clips] or [
        (f"utterance {i}", speechlike(int(rng.integers(1200, 4000)), rng)) for i in range(40)
    ]
    eot: list[float] = []
    ttfa: list[float] = []
    cut_offs = 0
    extended = 0
    for i, (text, x) in enumerate(signals):
        call = _vc(seed + i)
        await call.session.start()
        await call.until_agent_done()
        # a 500 ms pause in the middle of the utterance must not end the turn
        mid = x.size // 2
        y = np.concatenate([x[:mid], np.zeros(8000, dtype=np.float32), x[mid:]])
        call.session.stt.links[0].expect(text)  # type: ignore[attr-defined]
        await call.quiet(300)
        y = y + call.floor(int(np.ceil(y.size / 16)))[: y.size]
        await call.feed(y)
        await call.quiet(1600)
        lat = call.of("latency")
        turns = [e for e in call.of("transcript") if e.get("role") == "caller"]
        if len(turns) > 1:
            cut_offs += 1
        if lat:
            eot.append(lat[0]["eot_delay_ms"])
            ttfa.append(lat[0]["total_ms"])
            extended += int(lat[0]["extended_wait"])
    # barge-in: caller speaks over the greeting at a random point
    stops: list[float] = []
    heard: list[float] = []
    for i, (_, x) in enumerate(signals[:30]):
        call = _vc(seed + 100 + i)
        await call.session.start()
        await call.quiet(int(rng.integers(800, 3000)))
        await call.feed(x[: IN_RATE * 2])
        b = call.of("barge_in")
        if b:
            stops.append(b[0]["stop_ms"])
            heard.append(b[0]["heard_fraction"])
    missed = 30 - len(stops) if len(signals) >= 30 else len(signals[:30]) - len(stops)
    # false interruptions: non speech sounds while the agent talks
    false = {}
    for kind in ("cough", "knock", "echo_leak", "background_tv"):
        hits = 0
        trials = 20
        for t in range(trials):
            call = _vc(seed + 1000 + t)
            await call.session.start()
            await call.quiet(600)
            if kind == "cough":
                s = speechlike(140, rng, level_db=-10)
            elif kind == "knock":
                s = speechlike(60, rng, level_db=-6)
            elif kind == "echo_leak":
                s = speechlike(2500, rng, level_db=-50)
            else:
                s = speechlike(3000, rng, level_db=-46)
            await call.feed(s)
            await call.quiet(400)
            hits += bool(call.of("barge_in"))
        false[kind] = rate(hits, trials)
    return {
        "audio_source": source,
        "clips": len(signals),
        "end_of_turn_delay_ms": dist(eot),
        "extended_waits": extended,
        "false_cut_offs_with_500ms_pause": rate(cut_offs, len(signals)),
        "time_to_first_audio_ms_mock_providers": dist(ttfa),
        "barge_in_stop_ms": dist(stops),
        "barge_in_missed": missed,
        "barge_in_heard_fraction": dist(heard),
        "false_interruptions": false,
        "note": "Stop time = detection window on audio time plus measured server time. "
        "Client side audio stop (Web Audio source.stop) is measured in the browser, not here. "
        "Time to first audio here uses mock providers, so it is pipeline overhead only.",
    }


# speech suite (offline recompute from cached live transcripts) ------------------------------


def speech_from_cache() -> dict[str, Any] | None:
    from talkpilot.bench.speech import summarize_cache

    return summarize_cache()


# entry --------------------------------------------------------------------------------------


def run_suite(
    suite: str,
    *,
    seed: int = 42,
    limit: int = 0,
    out: str | None = None,
    parts: list[str] | None = None,
    cap: float = 1.0,
    pace: float = 1.0,
) -> Path:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    if suite == "live":
        from talkpilot.bench.live import run_live

        return run_live(seed=seed, limit=limit or 30, out=out, parts=parts, cap=cap, pace=pace)
    if suite != "offline":
        raise SystemExit("suite must be offline or live")
    shop = demo_shop(BENCH_TODAY)
    scenarios = generate(shop.conn, BENCH_TODAY, seed=seed)
    rule = RuleNLU()
    t0 = time.perf_counter()
    text = asyncio.run(
        text_suite(
            seed,
            {
                "rule_with_language_layer": (rule, normalize),
                "rule_without_language_layer": (rule, normalize_naive),
            },
            scenarios,
        )
    )
    realtime = asyncio.run(realtime_suite(seed))
    speech = speech_from_cache()
    data = {
        "meta": meta(
            "offline",
            seed,
            {
                "stt": "replay (transcript of the injected clip)",
                "llm": "rule NLU",
                "tts": "mock voice",
            },
        ),
        "summary": {
            "text": {k: v["summary"] for k, v in text.items()},
            "realtime": realtime,
            "speech_from_cached_live_transcripts": speech,
            "cost": {"note": "Mock providers cost nothing. Live costs are in the live suite."},
            "runtime_s": round(time.perf_counter() - t0, 1),
        },
        "scenarios": [s.as_dict() for s in scenarios],
        "results": {k: v["results"] for k, v in text.items()},
    }
    path = Path(out) if out else OUT_DIR / f"offline-seed{seed}.json"
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    from talkpilot.bench.report import write_markdown

    write_markdown(path)
    return path
