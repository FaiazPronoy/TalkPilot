from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("TALKPILOT_DB", str(tmp_path / "shop.db"))
    monkeypatch.setenv("TALKPILOT_MODE", "mock")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    from talkpilot.server import create_app

    return TestClient(create_app())


def drain(ws, until: str, limit: int = 400) -> list[dict]:  # type: ignore[no-untyped-def]
    seen = []
    for _ in range(limit):
        msg = ws.receive()
        if msg.get("text"):
            ev = json.loads(msg["text"])
            seen.append(ev)
            if ev["type"] == until:
                return seen
    raise AssertionError(f"no {until}")


def test_health_and_config_hide_the_key(client: TestClient) -> None:
    assert client.get("/api/health").json() == {"ok": True}
    cfg = client.get("/api/config").json()
    assert "key" not in json.dumps(cfg).lower().replace("live_available", "")


def test_text_call_over_websocket(client: TestClient) -> None:
    demo = client.get("/api/demo").json()
    c = next(x for x in demo["customers"] if x["status"] == "placed")
    with client.websocket_connect("/ws/call") as ws:
        ws.send_json({"type": "start", "live": False})
        hello = drain(ws, "hello")[-1]
        assert hello["live"] is False
        drain(ws, "reply_end")
        for line in ["order cancel korte chai", c["phone"], c["order_id"], "ha"]:
            ws.send_json({"type": "text", "text": line})
            drain(ws, "latency")
        ws.send_json({"type": "end"})
    calls = client.get("/api/calls").json()
    assert calls[0]["summary"]["actions"][0]["tool"] == "cancel_order"
    assert calls[0]["has_transcript"] is False  # storage is off unless the caller turns it on


def test_bench_file_path_traversal_refused(client: TestClient) -> None:
    assert client.get("/api/bench/..%2F..%2Fpyproject").status_code == 404
