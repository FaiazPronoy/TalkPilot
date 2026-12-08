"""Energy VAD with an adaptive noise floor, plus end of turn and barge-in logic.

All decisions run on audio time (frame counts), not wall time, so the same audio
gives the same decisions in a test, a benchmark and a live call.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from talkpilot.realtime.audio import F32, FRAME_MS, dbfs


@dataclass(slots=True)
class VADConfig:
    margin_db: float = 10.0  # speech is this far above the noise floor
    min_db: float = -48.0  # and above this absolute level
    floor_init_db: float = -60.0
    floor_rise_db: float = 0.05  # per frame, so the floor follows slow noise changes
    playback_margin_db: float = 6.0  # extra margin while the agent speaks (echo leak)


class EnergyVAD:
    def __init__(self, cfg: VADConfig | None = None) -> None:
        self.cfg = cfg or VADConfig()
        self.floor = self.cfg.floor_init_db
        self.last_db = -120.0

    def is_speech(self, frame: F32, *, agent_speaking: bool = False) -> bool:
        level = dbfs(frame)
        self.last_db = level
        margin = self.cfg.margin_db + (self.cfg.playback_margin_db if agent_speaking else 0.0)
        speech = level > max(self.floor + margin, self.cfg.min_db)
        if level < self.floor:
            self.floor = level
        elif not speech:
            self.floor = min(level, self.floor + self.cfg.floor_rise_db)
        return speech


@dataclass(slots=True)
class TurnConfig:
    min_speech_ms: int = 120  # ignore clicks shorter than this
    speculate_ms: int = 300  # start a speculative transcript after this much silence
    end_ms: int = 700  # normal end of turn
    extended_ms: int = 1300  # when the words so far look unfinished
    barge_in_ms: int = 300  # caller speech needed to interrupt the agent
    max_turn_ms: int = 30_000


@dataclass(slots=True)
class TurnEvent:
    kind: str  # speech_start, speculate, end_of_turn, barge_in
    at_ms: int  # audio time
    speech_end_ms: int = 0
    extended: bool = False


@dataclass
class TurnDetector:
    """Feed one 20 ms frame at a time. Emits speech_start, speculate, end_of_turn, barge_in.

    ``incomplete`` is asked once the speculative transcript is ready: if it says the
    caller has not finished (a phone number with eight digits, a trailing "ar"), the
    detector waits ``extended_ms`` instead of ``end_ms``.
    """

    cfg: TurnConfig = field(default_factory=TurnConfig)
    vad: EnergyVAD = field(default_factory=EnergyVAD)
    now_ms: int = 0
    in_speech: bool = False
    speech_ms: int = 0
    silence_ms: int = 0
    turn_started_ms: int = -1
    last_speech_ms: int = 0
    speculated: bool = False
    extended: bool = False
    barge_run_ms: int = 0
    incomplete: Callable[[], bool | None] | None = None

    def reset(self) -> None:
        self.in_speech = False
        self.speech_ms = 0
        self.silence_ms = 0
        self.turn_started_ms = -1
        self.speculated = False
        self.extended = False

    def push(self, frame: F32, *, agent_speaking: bool = False) -> list[TurnEvent]:
        self.now_ms += FRAME_MS
        speech = self.vad.is_speech(frame, agent_speaking=agent_speaking)
        out: list[TurnEvent] = []
        if agent_speaking:
            self.barge_run_ms = (
                self.barge_run_ms + FRAME_MS if speech else max(0, self.barge_run_ms - FRAME_MS)
            )
            if self.barge_run_ms >= self.cfg.barge_in_ms:
                self.barge_run_ms = 0
                out.append(TurnEvent("barge_in", self.now_ms))
                # the interrupting speech is the start of a new turn
                self.in_speech = True
                self.turn_started_ms = self.now_ms - self.cfg.barge_in_ms
                self.speech_ms = self.cfg.barge_in_ms
                self.silence_ms = 0
                self.last_speech_ms = self.now_ms
            return out
        self.barge_run_ms = 0
        if speech:
            self.speech_ms += FRAME_MS
            self.silence_ms = 0
            self.last_speech_ms = self.now_ms
            if not self.in_speech and self.speech_ms >= self.cfg.min_speech_ms:
                self.in_speech = True
                self.turn_started_ms = self.now_ms - self.speech_ms
                out.append(TurnEvent("speech_start", self.turn_started_ms))
            if self.speculated:
                # caller resumed: drop the speculative transcript
                self.speculated = False
                self.extended = False
                out.append(TurnEvent("resume", self.now_ms))
            return out
        if not self.in_speech:
            self.speech_ms = 0
            return out
        self.silence_ms += FRAME_MS
        if not self.speculated and self.silence_ms >= self.cfg.speculate_ms:
            self.speculated = True
            out.append(TurnEvent("speculate", self.now_ms, self.last_speech_ms))
        limit = self.cfg.end_ms
        if self.incomplete is not None and self.speculated:
            verdict = self.incomplete()
            if verdict is None:
                # transcript not back yet: do not end before it is
                limit = (
                    max(limit, self.silence_ms + FRAME_MS)
                    if self.silence_ms < self.cfg.extended_ms
                    else limit
                )
            elif verdict:
                self.extended = True
                limit = self.cfg.extended_ms
        if self.silence_ms >= limit or self.now_ms - self.turn_started_ms > self.cfg.max_turn_ms:
            out.append(TurnEvent("end_of_turn", self.now_ms, self.last_speech_ms, self.extended))
            self.reset()
        return out
