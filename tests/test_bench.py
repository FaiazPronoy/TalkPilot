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
