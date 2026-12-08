"""Per turn latency traces and the call store.

Latency traces hold timings and provider names only. Transcripts are stored only when
the caller visible "Save transcripts" setting is on. Audio is never stored.
"""

from __future__ import annotations

import json
import sqlite3
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


@dataclass(slots=True)
class TurnTrace:
    turn: int
    eot_delay_ms: float = 0.0  # audio time from the end of speech to the end of turn decision
    stt_ms: float = 0.0
    spec_hit: bool = False  # the speculative transcript was used
    llm_ms: float = 0.0
    tool_ms: float = 0.0
    tts_first_byte_ms: float = 0.0
    total_ms: float = 0.0  # end of turn decision to first agent audio byte
    filler: bool = False
    extended_wait: bool = False
    providers: dict[str, str] = field(default_factory=dict)
    cost_usd: float = 0.0

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


class CallStore:
    def __init__(self, path: str | Path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(path), check_same_thread=False)
        self.conn.execute(
            "CREATE TABLE IF NOT EXISTS calls (id TEXT PRIMARY KEY, started REAL, ended REAL, "
            "summary_json TEXT, traces_json TEXT, transcript_json TEXT)"
        )
        self.conn.commit()

    def save(
        self,
        call_id: str,
        started: float,
        summary: dict[str, Any],
        traces: list[TurnTrace],
        transcript: list[tuple[str, str]] | None,
    ) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO calls VALUES (?,?,?,?,?,?)",
            (
                call_id,
                started,
                time.time(),
                json.dumps(summary, ensure_ascii=False),
                json.dumps([t.as_dict() for t in traces]),
                json.dumps(transcript, ensure_ascii=False) if transcript is not None else None,
            ),
        )
        self.conn.commit()

    def recent(self, n: int = 20) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT id, started, ended, summary_json, traces_json, transcript_json IS NOT NULL "
            "FROM calls ORDER BY started DESC LIMIT ?",
            (n,),
        ).fetchall()
        return [
            {
                "id": r[0],
                "started": r[1],
                "ended": r[2],
                "summary": json.loads(r[3]),
                "traces": json.loads(r[4]),
                "has_transcript": bool(r[5]),
            }
            for r in rows
        ]
