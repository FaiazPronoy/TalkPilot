"""Metric functions for TalkPilotBench."""

from __future__ import annotations

import statistics
from datetime import date
from typing import Any

from talkpilot.language.lexicon import LEXICON
from talkpilot.language.normalizer import normalize
from talkpilot.language.text import script_of, tokenize


def percentile(xs: list[float], p: float) -> float | None:
    if not xs:
        return None
    s = sorted(xs)
    k = (len(s) - 1) * p / 100
    lo, hi = int(k), min(int(k) + 1, len(s) - 1)
    return round(s[lo] + (s[hi] - s[lo]) * (k - lo), 2)


def dist(xs: list[float]) -> dict[str, Any]:
    return {
        "n": len(xs),
        "p50": percentile(xs, 50),
        "p95": percentile(xs, 95),
        "mean": round(statistics.fmean(xs), 2) if xs else None,
        "max": round(max(xs), 2) if xs else None,
    }


def rate(num: int, den: int) -> dict[str, Any]:
    return {"num": num, "den": den, "rate": round(num / den, 4) if den else None}


# speech ---------------------------------------------------------------------------


def _align(ref: list[str], hyp: list[str]) -> tuple[int, list[bool]]:
    """Edit distance and, for each reference word, whether it was matched exactly."""
    n, m = len(ref), len(hyp)
    d = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        d[i][0] = i
    for j in range(m + 1):
        d[0][j] = j
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            d[i][j] = min(
                d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (ref[i - 1] != hyp[j - 1])
            )
    ok = [False] * n
    i, j = n, m
    while i > 0 and j > 0:
        if d[i][j] == d[i - 1][j - 1] + (ref[i - 1] != hyp[j - 1]):
            ok[i - 1] = ref[i - 1] == hyp[j - 1]
            i, j = i - 1, j - 1
        elif d[i][j] == d[i - 1][j] + 1:
            i -= 1
        else:
            j -= 1
    return d[n][m], ok


def words(text: str) -> list[str]:
    return tokenize(text)


def concept_words(text: str) -> list[str]:
    """Script agnostic form: known words become their concept, so "cancel" and "ক্যানসেল" match."""
    return [LEXICON.get(t, t) for t in tokenize(text)]


def wer(ref: str, hyp: str, *, concepts: bool = False) -> tuple[int, int]:
    f = concept_words if concepts else words
    r, h = f(ref), f(hyp)
    e, _ = _align(r, h)
    return e, len(r)


def cer(ref: str, hyp: str) -> tuple[int, int]:
    r = "".join(words(ref))
    h = "".join(words(hyp))
    e, _ = _align(list(r), list(h))
    return e, len(r)


def switch_point_accuracy(ref: str, hyp: str) -> tuple[int, int]:
    """Reference words next to a change of script (Bangla next to Latin) that were matched."""
    r = words(ref)
    _, ok = _align(r, words(hyp))
    scripts = [script_of(t) for t in r]
    idx = []
    for i, s in enumerate(scripts):
        if s == "num":
            continue
        prev = scripts[i - 1] if i > 0 else s
        nxt = scripts[i + 1] if i + 1 < len(r) else s
        if (prev != s and prev != "num") or (nxt != s and nxt != "num"):
            idx.append(i)
    return sum(ok[i] for i in idx), len(idx)


def entity_hits(truth: dict[str, Any], hyp: str, today: date) -> dict[str, bool]:
    nu = normalize(hyp, today=today, expect="order_id")
    out: dict[str, bool] = {}
    for k, v in truth.items():
        if k == "phone":
            out[k] = v in nu.values("phone")
        elif k == "order_id":
            out[k] = v in nu.values("order_id")
        elif k == "money":
            out[k] = float(v) in [float(x) for x in nu.values("money")]  # type: ignore[arg-type]
        elif k == "date":
            out[k] = v in nu.values("date")
        elif k in ("area", "road", "house"):
            a = nu.last("address")
            got = a.value.get(k) if a else None
            out[k] = str(got) == str(v)
    return out
