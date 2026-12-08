"""Write a readable Markdown summary next to each result JSON."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def pct(r: dict[str, Any] | None) -> str:
    if not r or r.get("rate") is None:
        return "n/a"
    return f"{100 * r['rate']:.1f}% ({r['num']}/{r['den']})"


def ms(d: dict[str, Any] | None) -> str:
    if not d or d.get("p50") is None:
        return "n/a"
    return f"p50 {d['p50']} / p95 {d['p95']} (n={d['n']})"


def write_markdown(path: Path) -> Path:
    data = json.loads(path.read_text(encoding="utf-8"))
    m = data["meta"]
    s = data["summary"]
    lines = [
        f"# TalkPilotBench {m['suite']} run, seed {m['seed']}",
        "",
        f"Date {m['date']}, commit `{m['commit'][:10]}`{' (uncommitted changes)' if m['dirty'] else ''}, "
        f"{m['machine']['os']}, {m['machine']['cores']} cores, {m['machine']['ram_gb']} GB RAM, "
        f"Python {m['machine']['python']}.",
        f"Providers: {json.dumps(m['providers'], ensure_ascii=False)}. All data is synthetic.",
        "",
    ]
    text = s.get("text") or {}
    if text:
        lines += [
            "## Text and task suite",
            "",
            "| Configuration | Task success | Wrong action | Correct tool | Correct args | "
            "Unneeded confirmation | Handoff correct |",
            "|---|---|---|---|---|---|---|",
        ]
        for name, t in text.items():
            lines.append(
                f"| {name} | {pct(t['task_success'])} | {pct(t['wrong_action'])} | "
                f"{pct(t['correct_tool'])} | {pct(t['correct_args'])} | "
                f"{pct(t['unnecessary_confirmation'])} | {pct(t['handoff_correct'])} |"
            )
        first = next(iter(text.values()))
        lines += [
            "",
            "By category (first configuration):",
            "",
            "| Category | n | Success | Wrong action |",
            "|---|---|---|---|",
        ]
        for c, v in first["by_category"].items():
            lines.append(f"| {c} | {v['n']} | {pct(v['success'])} | {pct(v['wrong_action'])} |")
        lines.append("")
    rt = s.get("realtime")
    if rt:
        lines += [
            "## Real time suite",
            "",
            f"Audio: {rt['audio_source']}, {rt['clips']} clips.",
            "",
            "| Metric | Value |",
            "|---|---|",
            f"| End of turn delay (ms) | {ms(rt['end_of_turn_delay_ms'])} |",
            f"| False cut-offs with a 500 ms pause | {pct(rt['false_cut_offs_with_500ms_pause'])} |",
            f"| Time to first audio, mock providers (ms) | {ms(rt['time_to_first_audio_ms_mock_providers'])} |",
            f"| Barge-in stop time (ms) | {ms(rt['barge_in_stop_ms'])} |",
            f"| Barge-ins missed | {rt['barge_in_missed']} |",
        ]
        for k, v in rt["false_interruptions"].items():
            lines.append(f"| False interruptions: {k} | {pct(v)} |")
        lines += ["", rt["note"], ""]
    sp = s.get("speech_from_cached_live_transcripts") or s.get("speech")
    if sp:
        lines += [
            "## Speech (from saved transcripts)",
            "",
            "| Provider, condition | Clips | WER | CER | Concept WER | Switch point acc. | Phone | Order ID | Money | Latency |",
            "|---|---|---|---|---|---|---|---|---|---|",
        ]
        for k, v in sp.items():
            ea = v["entity_accuracy"]

            def e(name: str, ea: dict[str, Any] = ea) -> str:
                x = ea.get(name)
                return f"{x['hit']}/{x['n']}" if x else "n/a"

            lines.append(
                f"| {k} | {v['clips']} | {v['wer']} | {v['cer']} | {v['concept_wer']} | "
                f"{v['switch_point_accuracy']} | {e('phone')} | {e('order_id')} | {e('money')} | "
                f"{ms(v['latency_ms'])} |"
            )
        lines.append("")
    llm = s.get("llm")
    if isinstance(llm, dict):
        lines += [
            "## Live understanding (Gemini) on the same scenarios",
            "",
            f"Scenarios: {len(llm.get('scenarios', []))}, stratified across categories.",
            "",
            "| Configuration | Task success | Wrong action | Correct tool | Handoff correct | "
            "LLM failures | LLM p50 ms |",
            "|---|---|---|---|---|---|---|",
        ]
        for name, t in llm.items():
            if name == "scenarios" or not isinstance(t, dict) or "task_success" not in t:
                continue
            lat = t.get("llm_ms") or {}
            lines.append(
                f"| {name} | {pct(t['task_success'])} | {pct(t['wrong_action'])} | "
                f"{pct(t['correct_tool'])} | {pct(t['handoff_correct'])} | "
                f"{t.get('llm_failures', 0)}/{t.get('llm_calls', 0)} | {lat.get('p50', 'n/a')} |"
            )
        lines.append("")
    for key in ("tts", "e2e", "cost"):
        if isinstance(s.get(key), dict):
            body = {k: v for k, v in s[key].items() if k != "rows"}
            lines += [
                f"## {key.upper()}",
                "",
                "```",
                json.dumps(body, ensure_ascii=False, indent=1),
                "```",
                "",
            ]
    out = path.with_suffix(".md")
    out.write_text("\n".join(lines), encoding="utf-8")
    return out
