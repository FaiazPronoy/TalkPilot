"""PCM helpers: conversion, resampling, levels, and degradations for the benchmark."""

from __future__ import annotations

import io
import wave
from pathlib import Path

import numpy as np
import numpy.typing as npt

F32 = npt.NDArray[np.float32]

IN_RATE = 16_000  # caller audio
OUT_RATE = 24_000  # agent audio
FRAME_MS = 20
FRAME = IN_RATE * FRAME_MS // 1000  # 320 samples


def pcm_to_f32(pcm: bytes) -> F32:
    return (np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768.0).astype(np.float32)


def f32_to_pcm(x: F32) -> bytes:
    y = np.clip(x, -1.0, 1.0)
    return (y * 32767.0).astype("<i2").tobytes()


def dbfs(x: F32) -> float:
    if x.size == 0:
        return -120.0
    rms = float(np.sqrt(np.mean(np.square(x, dtype=np.float64))))
    return 20.0 * np.log10(max(rms, 1e-6))


def _lowpass_kernel(cutoff: float, taps: int = 63) -> F32:
    n = np.arange(taps) - (taps - 1) / 2
    h = np.sinc(2 * cutoff * n) * np.hamming(taps)
    return (h / h.sum()).astype(np.float32)


def resample(x: F32, src: int, dst: int) -> F32:
    """Rational resampling with a windowed sinc filter. Good enough for speech."""
    if src == dst or x.size == 0:
        return x.astype(np.float32)
    from math import gcd

    g = gcd(src, dst)
    up, down = dst // g, src // g
    y = np.zeros(x.size * up, dtype=np.float32)
    y[::up] = x * up
    cutoff = 0.5 / max(up, down)
    y = np.convolve(y, _lowpass_kernel(cutoff, 31 * max(up, down) | 1), mode="same").astype(
        np.float32
    )
    return y[::down].astype(np.float32)


def read_wav(path: str | Path) -> tuple[F32, int]:
    with wave.open(str(path), "rb") as w:
        if w.getsampwidth() != 2:
            raise ValueError("16 bit PCM WAV expected")
        rate = w.getframerate()
        ch = w.getnchannels()
        data = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32) / 32768.0
    if ch > 1:
        data = data.reshape(-1, ch).mean(axis=1)
    return data.astype(np.float32), rate


def wav_bytes(x: F32, rate: int) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(f32_to_pcm(x))
    return buf.getvalue()


def write_wav(path: str | Path, x: F32, rate: int) -> None:
    Path(path).write_bytes(wav_bytes(x, rate))


def frames(x: F32, size: int = FRAME) -> list[F32]:
    n = x.size // size
    return [x[i * size : (i + 1) * size] for i in range(n)]


# Degradations used by the audio suite ------------------------------------------


def add_noise(x: F32, snr_db: float, rng: np.random.Generator, kind: str = "white") -> F32:
    noise = rng.standard_normal(x.size).astype(np.float32)
    if kind == "pink":
        # 1/f approximation: cumulative sum with leak, then normalize
        noise = np.convolve(noise, np.exp(-np.arange(64) / 16.0).astype(np.float32), mode="same")
    speech_power = float(np.mean(np.square(x))) or 1e-8
    noise_power = float(np.mean(np.square(noise))) or 1e-8
    scale = np.sqrt(speech_power / (noise_power * 10 ** (snr_db / 10)))
    return (x + noise * scale).astype(np.float32)


def phone_band(x: F32, rate: int) -> F32:
    """Narrowband phone channel: 8 kHz, 300 to 3400 Hz, 8 bit mu-law, back to the input rate."""
    y = resample(x, rate, 8000)
    spec = np.fft.rfft(y)
    f = np.fft.rfftfreq(y.size, 1 / 8000)
    spec[(f < 300) | (f > 3400)] = 0
    y = np.fft.irfft(spec, n=y.size).astype(np.float32)
    mu = 255.0
    comp = np.sign(y) * np.log1p(mu * np.abs(np.clip(y, -1, 1))) / np.log1p(mu)
    q = np.round(comp * 127) / 127
    y = (np.sign(q) * (np.power(1 + mu, np.abs(q)) - 1) / mu).astype(np.float32)
    return resample(y, 8000, rate)


def tone(ms: int, rate: int, freq: float = 220.0, level_db: float = -30.0) -> F32:
    n = int(rate * ms / 1000)
    t = np.arange(n) / rate
    amp = 10 ** (level_db / 20)
    env = np.minimum(1.0, np.minimum(t, (n / rate) - t) * 50)
    return (amp * env * np.sin(2 * np.pi * freq * t)).astype(np.float32)


def silence(ms: int, rate: int = IN_RATE) -> F32:
    return np.zeros(int(rate * ms / 1000), dtype=np.float32)
