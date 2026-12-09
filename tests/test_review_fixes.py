"""Regression tests for the 9 Dec 2026 review fixes."""

from __future__ import annotations

import base64
import json
from datetime import date
from pathlib import Path
from typing import Any

import httpx
import pytest
from conftest import customer, other_customer_order
from fastapi.testclient import TestClient

from talkpilot.config import settings
from talkpilot.dialogue.manager import DialogueManager
from talkpilot.language.normalizer import normalize
from talkpilot.providers.base import ProviderError
from talkpilot.providers.factory import build
from talkpilot.providers.gemini import GeminiTTS, GeminiUnderstander
from talkpilot.providers.rule_nlu import RuleNLU
from talkpilot.safety.guards import SpendMeter
from talkpilot.tools.shop import PHONE_LOCK_SECONDS, CallContext, Shop

TODAY = date(2026, 12, 8)

# writes need the order ID ------------------------------------------------------


def test_name_verified_caller_can_read_but_not_write(shop: Shop) -> None:
    c = customer(shop, "placed")
    ctx = CallContext("n1")
    assert shop.verify_customer(ctx, c["phone"], name=c["name"].split()[0]).ok
    assert shop.get_delivery_status(ctx, c["order_id"]).ok
    for res in (
        shop.cancel_order(ctx, c["order_id"], dry_run=True),
        shop.cancel_order(ctx, c["order_id"]),
        shop.create_return(ctx, c["order_id"]),
    ):
        assert res.code == "needs_order_id"
    assert shop.snapshot()["orders"][c["order_id"]][0] == "placed"

    assert shop.prove_order(ctx, c["order_id"]).ok
    assert shop.cancel_order(ctx, c["order_id"]).code == "ok"


def test_prove_order_refuses_someone_elses_order(shop: Shop) -> None:
    c = customer(shop, "placed")
    ctx = CallContext("n2")
    assert shop.verify_customer(ctx, c["phone"], name=c["name"].split()[0]).ok
    other = other_customer_order(shop, c["phone"])
    assert shop.prove_order(ctx, other).code == "not_found"
    assert other not in ctx.proven_orders
    assert shop.prove_order(CallContext("n3"), c["order_id"]).code == "not_verified"


class IdCopier:
    """Rule NLU, but it adds the caller's order ID to every proposal, as a model copying
    the ID from the agent's earlier replies would."""

    name = "gemini:copier"

    def __init__(self, order_id: str) -> None:
        self.order_id = order_id

    async def propose(self, nu: Any, state: Any) -> Any:
        res = await RuleNLU().propose(nu, state)
        res.proposal.args = {**res.proposal.args, "order_id": self.order_id}
        res.proposal.source = self.name
        return res


async def test_an_order_id_from_the_model_does_not_unlock_writes(shop: Shop) -> None:
    c = customer(shop, "placed")
    m = DialogueManager(shop, IdCopier(c["order_id"]), call_id="n6", today=TODAY)
    m.opening()
    await m.handle("order cancel korte chai")
    await m.handle(c["phone"])
    turn = await m.handle(f"amar nam {c['name'].split()[0]}")
    assert turn.asks == "order_id"
    assert m.state.pending is None
    assert "verify_order" not in [e.tool for e in turn.tool_events]
    turn = await m.handle(c["order_id"])
    assert turn.asks == "confirm"


async def test_dialogue_asks_for_the_order_id_before_a_write(shop: Shop) -> None:
    c = customer(shop, "placed")
    m = DialogueManager(shop, RuleNLU(), call_id="n4", today=TODAY)
    m.opening()
    await m.handle("order cancel korte chai")
    await m.handle(c["phone"])
    turn = await m.handle(f"amar nam {c['name'].split()[0]}")
    assert turn.asks == "order_id"
    assert m.state.pending is None
    turn = await m.handle(c["order_id"])
    assert turn.asks == "confirm"
    assert [e.tool for e in turn.tool_events] == ["verify_order", "cancel_order"]
    turn = await m.handle("ha")
    assert m.state.actions_done == [
        {"tool": "cancel_order", "order_id": c["order_id"], "code": "ok"}
    ]


async def test_dialogue_refuses_a_proof_with_another_customers_id(shop: Shop) -> None:
    c = customer(shop, "placed")
    other = other_customer_order(shop, c["phone"])
    m = DialogueManager(shop, RuleNLU(), call_id="n5", today=TODAY)
    m.opening()
    await m.handle("order cancel korte chai")
    await m.handle(c["phone"])
    await m.handle(f"amar nam {c['name'].split()[0]}")
    turn = await m.handle(other)
    assert turn.asks == "order_id" and m.state.pending is None
    assert shop.snapshot()["orders"][other][0] == "placed"


# failed checks count per phone across calls -----------------------------------------


def test_failed_verification_locks_the_phone_across_calls(shop: Shop) -> None:
    now = [0.0]
    shop.clock = lambda: now[0]
    c = customer(shop, "placed")
    for i in range(3):
        ctx = CallContext(f"call-{i}")  # a new call each time
        assert shop.verify_customer(ctx, c["phone"], "KT-00000").code == "mismatch"
    fresh = CallContext("call-next")
    assert shop.verify_customer(fresh, c["phone"], c["order_id"]).code == "locked"
    assert fresh.customer_id is None
    now[0] = PHONE_LOCK_SECONDS + 1
    assert shop.verify_customer(fresh, c["phone"], c["order_id"]).ok


def test_success_clears_earlier_failures(shop: Shop) -> None:
    c = customer(shop, "placed")
    for _ in range(2):
        shop.verify_customer(CallContext("x"), c["phone"], "KT-00000")
    assert shop.verify_customer(CallContext("y"), c["phone"], c["order_id"]).ok
    shop.verify_customer(CallContext("z"), c["phone"], "KT-00000")
    assert shop.verify_customer(CallContext("w"), c["phone"], c["order_id"]).ok


# a write and its audit rows are one transaction ----------------------------------------


def test_failed_audit_write_rolls_back_the_cancel(
    shop: Shop, monkeypatch: pytest.MonkeyPatch
) -> None:
    c = customer(shop, "placed")
    ctx = CallContext("tx")
    assert shop.verify_customer(ctx, c["phone"], c["order_id"]).ok

    def broken(*_: Any, **__: Any) -> None:
        raise RuntimeError("disk full")

    monkeypatch.setattr(shop, "_record", broken)
    with pytest.raises(RuntimeError):
        shop.cancel_order(ctx, c["order_id"])
    assert shop.snapshot()["orders"][c["order_id"]][0] == "placed"
    events = shop.conn.execute(
        "SELECT COUNT(*) FROM order_events WHERE order_id=?", (c["order_id"],)
    ).fetchone()[0]
    assert events == 0


# malformed Gemini replies become provider errors -------------------------------------


def _client(handler: Any) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def test_understander_turns_a_non_json_reply_into_a_provider_error() -> None:
    llm = GeminiUnderstander("fake-key")
    await llm.c.http.aclose()
    llm.c.http = _client(lambda _: httpx.Response(200, text="<html>proxy error</html>"))
    with pytest.raises(ProviderError):
        await llm.propose(normalize("order kothay"), _state())
    await llm.aclose()


async def test_understander_turns_an_odd_shape_into_a_provider_error() -> None:
    llm = GeminiUnderstander("fake-key")
    await llm.c.http.aclose()
    llm.c.http = _client(lambda _: httpx.Response(200, json={"candidates": [None]}))
    with pytest.raises(ProviderError):
        await llm.propose(normalize("order kothay"), _state())
    await llm.aclose()


async def test_tts_turns_a_broken_stream_into_a_provider_error() -> None:
    tts = GeminiTTS("fake-key")
    await tts.http.aclose()
    tts.http = _client(lambda _: httpx.Response(200, text="data: {not json\n\n"))
    with pytest.raises(ProviderError):
        async for _ in tts.stream("hello"):
            pass
    await tts.aclose()


async def test_tts_drops_an_odd_trailing_byte() -> None:
    audio = base64.b64encode(b"\x01\x02\x03").decode()
    line = json.dumps({"candidates": [{"content": {"parts": [{"inlineData": {"data": audio}}]}}]})
    tts = GeminiTTS("fake-key")
    await tts.http.aclose()
    tts.http = _client(lambda _: httpx.Response(200, text=f"data: {line}\n\n"))
    chunks = [c.pcm async for c in tts.stream("hello")]
    assert chunks[0] == b"\x01\x02"
    await tts.aclose()


def _state() -> Any:
    from talkpilot.dialogue.types import DialogueState

    return DialogueState(call_id="g")


# live calls close their HTTP clients ---------------------------------------------------


async def test_live_providers_close_their_clients(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key")
    prov = build(settings(), live=True, cap_usd=0.05)
    clients = [link.c.http for link in prov.stt.links] + [
        link.http for link in prov.tts.links if hasattr(link, "http")
    ]
    assert clients and not any(c.is_closed for c in clients)
    await prov.aclose()
    assert all(c.is_closed for c in clients)


# the daily cap holds with calls running at the same time ------------------------------


def test_spend_reservations_keep_concurrent_calls_under_the_daily_cap() -> None:
    meter = SpendMeter(per_call_cap=0.05, per_day_cap=0.12)
    held = [meter.reserve() for _ in range(4)]
    assert held == [0.05, 0.05, pytest.approx(0.02), 0.0]
    assert sum(held) <= meter.per_day_cap + 1e-9
    meter.settle(held[0], 0.01)
    assert meter.day_total == pytest.approx(0.01)
    assert meter.reserve() == pytest.approx(0.04)  # the unspent part came back


# the call socket survives bad messages ------------------------------------------------


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("TALKPILOT_DB", str(tmp_path / "shop.db"))
    monkeypatch.setenv("TALKPILOT_MODE", "mock")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    from talkpilot.server import create_app

    return TestClient(create_app())


def test_bad_messages_do_not_end_the_call(client: TestClient) -> None:
    with client.websocket_connect("/ws/call") as ws:
        ws.send_json({"type": "start", "live": False})
        seen = _drain(ws, "reply_end")
        assert seen[0]["type"] == "hello"
        ws.send_text("{not json")
        assert _drain(ws, "error")[-1]["error"] == "bad_message"
        ws.send_text("[1, 2]")
        assert _drain(ws, "error")[-1]["error"] == "bad_message"
        ws.send_json({"type": "playback", "id": "abc", "played_ms": None})
        ws.send_json({"type": "sim_clip", "clip": ["a"]})
        ws.send_json({"type": "text", "text": "order kothay?"})
        assert _drain(ws, "latency")[-1]["type"] == "latency"
        ws.send_json({"type": "end"})


def test_a_first_message_that_is_not_an_object_closes_the_call(client: TestClient) -> None:
    from starlette.websockets import WebSocketDisconnect

    with client.websocket_connect("/ws/call") as ws:
        ws.send_text("[]")
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()


def _drain(ws: Any, until: str, limit: int = 400) -> list[dict[str, Any]]:
    seen = []
    for _ in range(limit):
        msg = ws.receive()
        if msg.get("text"):
            ev = json.loads(msg["text"])
            seen.append(ev)
            if ev["type"] == until:
                return seen
    raise AssertionError(f"no {until}")


async def test_an_order_id_from_the_model_does_not_verify_the_caller(shop: Shop) -> None:
    c = customer(shop, "placed")
    m = DialogueManager(shop, IdCopier(c["order_id"]), call_id="n7", today=TODAY)
    m.opening()
    await m.handle("order cancel korte chai")
    turn = await m.handle(c["phone"])
    assert turn.asks == "verify_more"
    assert m.ctx.customer_id is None
