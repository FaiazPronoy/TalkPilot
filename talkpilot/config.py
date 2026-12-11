"""Settings from the environment and the optional .env file. Keys are never logged."""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
EVIDENCE = ROOT / "evidence"
BENCH_TODAY = date(2026, 12, 8)  # fixed shop date for reproducible runs


def load_env(path: Path = ROOT / ".env") -> None:
    """Read KEY=VALUE lines into os.environ without overwriting what is already set."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


@dataclass(frozen=True)
class Settings:
    gemini_key: str | None
    mode: str  # "mock" or "live"
    today: date
    db_path: str
    host: str
    port: int
    # Extra Host names a browser may use to reach the console (besides loopback).
    allowed_hosts: tuple[str, ...] = ()

    @property
    def has_live(self) -> bool:
        return self.mode == "live" and bool(self.gemini_key)

    def redacted(self) -> dict[str, object]:
        return {
            "mode": self.mode,
            "live_available": self.has_live,  # TALKPILOT_MODE=mock keeps a keyed server offline
            "today": self.today.isoformat(),
        }


def settings() -> Settings:
    load_env()
    key = os.environ.get("GEMINI_API_KEY") or None
    mode = os.environ.get("TALKPILOT_MODE", "live" if key else "mock")
    today_s = os.environ.get("TALKPILOT_TODAY")
    today = date.fromisoformat(today_s) if today_s else BENCH_TODAY
    host = os.environ.get("TALKPILOT_HOST", "127.0.0.1")
    return Settings(
        gemini_key=key,
        mode=mode,
        today=today,
        db_path=os.environ.get("TALKPILOT_DB", str(ROOT / ".talkpilot" / "shop.db")),
        host=host,
        port=int(os.environ.get("TALKPILOT_PORT", "8765")),
        allowed_hosts=tuple(
            h
            for h in (
                host,
                *(x.strip() for x in os.environ.get("TALKPILOT_ALLOWED_HOSTS", "").split(",")),
            )
            if h and h not in ("0.0.0.0", "::")  # noqa: S104 - wildcards are not names
        ),
    )
