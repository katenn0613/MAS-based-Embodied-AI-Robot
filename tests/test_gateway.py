import json

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from backend import main


@pytest.fixture
def client(tmp_path, monkeypatch):
    for key, value in dict(log_dir=tmp_path, max_sessions=2, rate_limit_per_min=0).items():
        monkeypatch.setattr(main.settings, key, value)
    from pydantic import SecretStr

    for key in ["access_passphrase", "deepseek_api_key"]:
        monkeypatch.setattr(main.settings, key, SecretStr(""))
    with TestClient(main.app) as app:
        yield app


def test_isolated_sessions_and_export(client):
    assert client.get("/health").json()["status"] == "ok"
    assert client.get("/").status_code == 200
    assert client.get("/api/logs/export").status_code == 403
    with client.websocket_connect("/ws") as a, client.websocket_connect("/ws") as b:
        first, second = (ws.receive_json()["payload"] for ws in (a, b))
        assert first["session_id"] != second["session_id"]
        with pytest.raises(WebSocketDisconnect) as closed:
            with client.websocket_connect("/ws") as third:
                third.receive_json()
        assert closed.value.code == 4429
        a.send_json({"type": "user.text", "payload": {"text": "左转"}})
        while a.receive_json()["type"] != "robot.command":
            pass
        b.send_text("bad json")
        b.receive_json()
        assert b.receive_json()["payload"]["event"]["type"] == "input.rejected"
        for session in [first, second]:
            headers = {"Authorization": "Bearer " + session["export_token"]}
            result = client.get("/api/logs/export", headers=headers)
            assert result.status_code == 200
            assert all(
                json.loads(row)["session_id"] == session["session_id"]
                for row in result.text.splitlines()
            )
            assert ("左转" in result.text) == (session == first)
    assert client.get("/api/logs/export", headers=headers).status_code == 403


def test_optional_password(client, monkeypatch):
    from pydantic import SecretStr

    monkeypatch.setattr(main.settings, "access_passphrase", SecretStr("秘密"))
    with client.websocket_connect("/ws") as ws:
        assert ws.receive_json()["type"] == "auth.required"
        ws.send_text("bad")
        with pytest.raises(WebSocketDisconnect) as closed:
            ws.receive_json()
        assert closed.value.code == 4403
    with client.websocket_connect("/ws") as ws:
        ws.receive_json()
        ws.send_text("秘密")
        assert ws.receive_json()["type"] == "session.ready"


def test_immediate_disconnect_reclaims_slots(client):
    for _ in range(12):
        with client.websocket_connect("/ws") as ws:
            assert ws.receive_json()["type"] == "session.ready"
            ws.send_json({"type": "user.text", "payload": {"text": "前进"}})
        assert not main.manager.active
