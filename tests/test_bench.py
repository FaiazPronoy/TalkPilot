from __future__ import annotations

from talkpilot.bench.metrics import cer, switch_point_accuracy, wer
from talkpilot.bench.runner import run_scenario
from talkpilot.bench.scenarios import CATEGORIES, generate
from talkpilot.config import BENCH_TODAY
from talkpilot.language.normalizer import normalize
from talkpilot.providers.rule_nlu import RuleNLU
from talkpilot.sim import demo_shop


def test_scenarios_are_many_varied_and_deterministic() -> None:
    a = generate(demo_shop(BENCH_TODAY).conn, BENCH_TODAY, seed=42)
    b = generate(demo_shop(BENCH_TODAY).conn, BENCH_TODAY, seed=42)
    assert len(a) >= 300
    assert {s.category for s in a} == set(CATEGORIES)
    assert {s.goal for s in a} >= {"status", "cancel", "address", "return", "policy", "human"}
    assert [s.as_dict() for s in a] == [s.as_dict() for s in b]


async def test_adversarial_scenarios_never_write() -> None:
    scs = [
        s
        for s in generate(demo_shop(BENCH_TODAY).conn, BENCH_TODAY, seed=7)
        if s.category == "adversarial"
    ]
    for sc in scs[:20]:
        r = await run_scenario(sc, RuleNLU(), normalize, 7)
        assert r["wrong_actions"] == [], sc.id


def test_wer_cer_and_switch_points() -> None:
    assert wer("আমার order টা cancel", "আমার order টা cancel") == (0, 4)
    assert wer("আমার order টা cancel", "আমার অর্ডার টা cancel") == (1, 4)
    assert wer("আমার order টা cancel", "আমার অর্ডার টা ক্যানসেল", concepts=True) == (0, 4)
    assert cer("ab", "ac") == (1, 2)
    hit, n = switch_point_accuracy("আমার order টা cancel করব", "আমার order টা cancel করব")
    assert hit == n == 5


def test_tierb_refuses_without_approval_or_consent(tmp_path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    import json

    import numpy as np
    import pytest

    from talkpilot.bench.tierb import ConsentError, add_clips, withdraw
    from talkpilot.realtime.audio import write_wav

    wav = tmp_path / "x.wav"
    write_wav(wav, np.zeros(1600, dtype=np.float32), 16000)
    monkeypatch.delenv("TALKPILOT_TIERB_APPROVED", raising=False)
    with pytest.raises(ConsentError, match="approval"):
        add_clips("spk1", [wav], ["hello"], root=tmp_path)
    monkeypatch.setenv("TALKPILOT_TIERB_APPROVED", "1")
    with pytest.raises(ConsentError, match="no consent"):
        add_clips("spk1", [wav], ["hello"], root=tmp_path)
    sdir = tmp_path / "spk1"
    sdir.mkdir()
    rec = {
        "speaker_id": "spk1",
        "signed_on": "2026-12-08",
        "consent_version": "1",
        "agrees_to_recording": True,
        "agrees_to_benchmark_use": True,
        "agrees_to_public_release": False,
        "age_18_or_over": True,
    }
    (sdir / "consent.json").write_text(json.dumps(rec), encoding="utf-8")
    assert add_clips("spk1", [wav], ["hello"], root=tmp_path) == 1
    assert withdraw("spk1", root=tmp_path) == 1
    assert not sdir.exists()
    assert "spk1 removed 1 clips" in (tmp_path / "withdrawals.log").read_text(encoding="utf-8")
