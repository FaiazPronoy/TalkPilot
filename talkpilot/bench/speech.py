"""Speech metrics from saved STT transcripts.

The live suite saves every transcript to evidence/stt/transcripts.jsonl. The offline
suite recomputes all speech metrics from that file without any network call, so the
numbers can be checked by anyone with the repo.
"""

from __future__ import annotations

import json
from collections import defaultdict
from typing import Any

from talkpilot.bench.metrics import cer, dist, entity_hits, switch_point_accuracy, wer
from talkpilot.config import BENCH_TODAY, EVIDENCE, ROOT

CACHE = EVIDENCE / "stt" / "transcripts.jsonl"


def manifest() -> dict[str, dict[str, Any]]:
    path = ROOT / "data" / "audio" / "tierA" / "manifest.jsonl"
    if not path.exists():
        return {}
    items = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
    return {c["id"]: c for c in items}


def summarize_cache() -> dict[str, Any] | None:
    if not CACHE.exists():
        return None
    truth = manifest()
    rows = [json.loads(x) for x in CACHE.read_text(encoding="utf-8").splitlines() if x.strip()]
    # A clip that failed and was retried later counts once, by its latest row.
    latest: dict[tuple[str, str, str], dict[str, Any]] = {}
    for r in rows:
        latest[(r["provider"], r["condition"], r["clip"])] = r
    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for r in latest.values():
        if r["clip"] in truth:
            groups[(r["provider"], r["condition"])].append(r)
    out: dict[str, Any] = {}
    for (prov, cond), rs in sorted(groups.items()):
        we = wn = ce = cn = ke = kn = so = sn = 0
        ent_hit: dict[str, list[bool]] = defaultdict(list)
        failures = 0
        ms: list[float] = []
        for r in rs:
            t = truth[r["clip"]]
            if r.get("error"):
                failures += 1
                continue
            hyp = r["hyp"]
            ms.append(float(r["ms"]))
            e, n = wer(t["text"], hyp)
            we, wn = we + e, wn + n
            e, n = cer(t["text"], hyp)
            ce, cn = ce + e, cn + n
            e, n = wer(t["text"], hyp, concepts=True)
            ke, kn = ke + e, kn + n
            a, b = switch_point_accuracy(t["text"], hyp)
            so, sn = so + a, sn + b
            for k, v in entity_hits(t.get("entities", {}), hyp, BENCH_TODAY).items():
                ent_hit[k].append(v)
        out[f"{prov} | {cond}"] = {
            "clips": len(rs),
            "failures": failures,
            "wer": round(we / wn, 4) if wn else None,
            "cer": round(ce / cn, 4) if cn else None,
            "concept_wer": round(ke / kn, 4) if kn else None,
            "switch_point_accuracy": round(so / sn, 4) if sn else None,
            "switch_points": sn,
            "entity_accuracy": {
                k: {"hit": sum(v), "n": len(v), "rate": round(sum(v) / len(v), 4)}
                for k, v in sorted(ent_hit.items())
            },
            "latency_ms": dist(ms),
        }
    return out
