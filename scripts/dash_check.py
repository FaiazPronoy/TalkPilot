"""Fail if tracked text files contain em or en dashes, filler words or emoji.

Usage: python scripts/dash_check.py            (git tracked and staged files)
       python scripts/dash_check.py --all      (every text file under the repo)
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DASHES = {"—": "em dash", "–": "en dash", "‒": "figure dash", "―": "bar"}
FILLER = re.compile(r"\b(robust|seamless(ly)?|delve|delving|leverag(e|ing)|cutting-edge)\b", re.I)
EMOJI = re.compile("[\U0001f300-\U0001faff☀-➿\U0001f000-\U0001f2ff]")
TEXT = {
    ".py",
    ".md",
    ".ts",
    ".tsx",
    ".css",
    ".html",
    ".json",
    ".toml",
    ".txt",
    ".bat",
    ".yml",
    ".csv",
}
SKIP_PARTS = {"node_modules", ".venv", "dist", ".git", "__pycache__", ".mypy_cache", ".ruff_cache"}
# This file names the patterns it looks for.
SELF = Path(__file__).resolve()


def files(all_files: bool) -> list[Path]:
    if all_files:
        return [
            p
            for p in ROOT.rglob("*")
            if p.is_file() and p.suffix in TEXT and not (set(p.parts) & SKIP_PARTS)
        ]
    out = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],  # noqa: S607
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split("\n")
    return [ROOT / f for f in out if f and Path(f).suffix in TEXT and (ROOT / f).exists()]


def main() -> int:
    bad = 0
    for path in files("--all" in sys.argv):
        if path.resolve() == SELF or "package-lock" in path.name:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for n, line in enumerate(text.splitlines(), 1):
            for ch, name in DASHES.items():
                if ch in line:
                    print(f"{path.relative_to(ROOT)}:{n}: {name}")
                    bad += 1
            m = FILLER.search(line)
            if m:
                print(f"{path.relative_to(ROOT)}:{n}: filler word '{m.group(0)}'")
                bad += 1
            if EMOJI.search(line):
                print(f"{path.relative_to(ROOT)}:{n}: emoji")
                bad += 1
    print("dash check:", "clean" if not bad else f"{bad} problem(s)")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
