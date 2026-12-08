"""Tier B: consented recordings from real speakers. Tooling only; nothing is collected.

Flow, once the owner approves collection:
  1. The speaker reads docs/tierB/consent-form.md and signs it. The signed record is saved
     as data/consented/<speaker_id>/consent.json (see docs/tierB/metadata.md).
  2. The speaker records the prompt list with any recorder (phone app or browser) as WAV.
  3. `talkpilot tierb add` checks the consent record and ingests the clips with metadata and a
     SHA-256 of every file. It refuses without consent or without owner approval.
  4. `talkpilot tierb withdraw <speaker_id>` deletes the speaker's audio and metadata and keeps
     only a withdrawal line (speaker ID, date, file count) in data/consented/withdrawals.log.

data/consented/ is in .gitignore. Real voices never enter git.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import time
from pathlib import Path
from typing import Any

from talkpilot.config import DATA
from talkpilot.realtime.audio import IN_RATE, read_wav, resample, write_wav

ROOT_DIR = DATA / "consented"
APPROVAL_ENV = "TALKPILOT_TIERB_APPROVED"
REQUIRED = (
    "speaker_id",
    "signed_on",
    "consent_version",
    "agrees_to_recording",
    "agrees_to_benchmark_use",
    "agrees_to_public_release",
    "age_18_or_over",
)


class ConsentError(Exception):
    pass


def check_consent(speaker_dir: Path) -> dict[str, Any]:
    path = speaker_dir / "consent.json"
    if not path.exists():
        raise ConsentError(f"no consent record at {path}")
    rec: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    missing = [k for k in REQUIRED if k not in rec]
    if missing:
        raise ConsentError(f"consent record lacks {', '.join(missing)}")
    if rec.get("withdrawn"):
        raise ConsentError("consent was withdrawn")
    if not (rec["agrees_to_recording"] and rec["agrees_to_benchmark_use"]):
        raise ConsentError("speaker did not agree to recording and benchmark use")
    if not rec["age_18_or_over"]:
        raise ConsentError("speaker must be 18 or over")
    return rec


def add_clips(
    speaker_id: str, files: list[Path], texts: list[str], *, root: Path = ROOT_DIR
) -> int:
    if os.environ.get(APPROVAL_ENV) != "1":
        raise ConsentError(f"owner approval missing: set {APPROVAL_ENV}=1 after approving Tier B")
    if len(files) != len(texts):
        raise ConsentError("give one prompt text per file")
    sdir = root / speaker_id
    consent = check_consent(sdir)
    out = sdir / "clips"
    out.mkdir(parents=True, exist_ok=True)
    meta_path = sdir / "clips.jsonl"
    n = 0
    with meta_path.open("a", encoding="utf-8") as meta:
        for f, text in zip(files, texts, strict=True):
            x, rate = read_wav(f)
            dest = out / f"{speaker_id}-{int(time.time() * 1000)}-{n:03d}.wav"
            write_wav(dest, resample(x, rate, IN_RATE), IN_RATE)
            row = {
                "file": dest.name,
                "speaker_id": speaker_id,
                "text": text,
                "sha256": hashlib.sha256(dest.read_bytes()).hexdigest(),
                "consent_version": consent["consent_version"],
                "public_release": bool(consent["agrees_to_public_release"]),
                "added_on": time.strftime("%Y-%m-%d"),
                "synthetic": False,
            }
            meta.write(json.dumps(row, ensure_ascii=False) + "\n")
            n += 1
    return n


def withdraw(speaker_id: str, *, root: Path = ROOT_DIR) -> int:
    sdir = root / speaker_id
    if not sdir.exists():
        return 0
    count = len(list((sdir / "clips").glob("*.wav"))) if (sdir / "clips").exists() else 0
    shutil.rmtree(sdir)
    root.mkdir(parents=True, exist_ok=True)
    with (root / "withdrawals.log").open("a", encoding="utf-8") as log:
        log.write(f"{time.strftime('%Y-%m-%d')} {speaker_id} removed {count} clips\n")
    return count
