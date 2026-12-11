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


def test_reset_refuses_other_sites(client: TestClient) -> None:
    evil = client.post("/api/reset", headers={"Origin": "https://evil.example"})
    assert evil.status_code == 403
    rebind = {"Origin": "http://evil.example:8765", "Host": "evil.example:8765"}
    assert client.post("/api/reset", headers=rebind).status_code == 403  # DNS rebinding
    local = {"Origin": "http://127.0.0.1:8765", "Host": "127.0.0.1:8765"}
    assert client.post("/api/reset", headers=local).json()["ok"]
    assert client.post("/api/reset").json()["ok"]  # no Origin: curl, tests, the benchmark


def test_call_socket_refuses_other_sites(client: TestClient) -> None:
    from starlette.websockets import WebSocketDisconnect

    with (
        pytest.raises(WebSocketDisconnect) as refused,
        client.websocket_connect("/ws/call", headers={"Origin": "https://evil.example"}),
    ):
        pass
    assert refused.value.code == 1008
    local = {"Origin": "http://127.0.0.1:8765", "Host": "127.0.0.1:8765"}
    with client.websocket_connect("/ws/call", headers=local) as ws:
        ws.send_json({"type": "start", "live": False})
        assert drain(ws, "hello")[-1]["type"] == "hello"
        ws.send_json({"type": "end"})


def test_same_origin_rules() -> None:
    from talkpilot.server import same_origin

    assert same_origin(None, "127.0.0.1:8765")
    assert same_origin("http://127.0.0.1:8765", "127.0.0.1:8765")
    assert same_origin("http://localhost:5178", "localhost:5178")  # Vite dev proxy
    assert not same_origin("http://127.0.0.1:9999", "127.0.0.1:8765")
    assert not same_origin("null", "127.0.0.1:8765")  # sandboxed or file:// pages
    assert not same_origin("https://evil.example", None)
    # DNS rebinding: the attacker's own name resolves to 127.0.0.1, so Origin matches Host.
    assert not same_origin("http://evil.example:8765", "evil.example:8765")
    assert same_origin("http://[::1]:8765", "[::1]:8765")
    assert same_origin("http://talkpilot.localhost:8765", "talkpilot.localhost:8765")
    lan = frozenset({"127.0.0.1", "localhost", "::1", "192.168.0.5"})
    assert same_origin("http://192.168.0.5:8765", "192.168.0.5:8765", lan)


def test_mock_mode_stays_offline_with_a_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TALKPILOT_DB", str(tmp_path / "shop.db"))
    monkeypatch.setenv("TALKPILOT_MODE", "mock")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-not-real")
    from talkpilot.server import create_app

    client = TestClient(create_app())
    assert client.get("/api/config").json()["live_available"] is False
    with client.websocket_connect("/ws/call") as ws:
        ws.send_json({"type": "start", "live": True})
        hello = drain(ws, "hello")[-1]
        assert hello["live"] is False
        assert hello["providers"]["stt"] == "replay"
        ws.send_json({"type": "end"})
