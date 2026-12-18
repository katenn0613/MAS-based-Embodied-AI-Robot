"""Check the demo origin, including an Origin-checked WebSocket round trip."""

import argparse
import json
import os
import time
import urllib.request

from websockets.sync.client import connect

parser = argparse.ArgumentParser()
parser.add_argument("url", nargs="?", default="http://127.0.0.1:8000")
origin = parser.parse_args().url.rstrip("/")
for path in ["/health", "/", "/vendor/three.module.min.js"]:
    with urllib.request.urlopen(origin + path, timeout=15) as res:
        body = res.read()
        print(path, res.status, len(body), flush=True)
        if path == "/health":
            assert json.loads(body)["status"] == "ok"
        elif path == "/":
            assert b"js/main.js" in body
        else:
            assert b"Three.js" in body

with connect(origin.replace("http", "ws", 1) + "/ws", origin=origin, open_timeout=15) as ws:
    first = json.loads(ws.recv(timeout=10))
    if first["type"] == "auth.required":
        ws.send(os.environ["ACCESS_PASSPHRASE"])
        first = json.loads(ws.recv(timeout=10))
    assert first["type"] == "session.ready"
    start = time.monotonic()
    ws.send(json.dumps(dict(type="user.text", payload=dict(text="左转90度"))))
    while True:
        result = json.loads(ws.recv(timeout=8))
        if result["type"] == "robot.command":
            assert result["payload"]["action"] == dict(type="rotate", angle_deg=90)
            print("robot.command", round((time.monotonic() - start) * 1000, 1), "ms")
            break
    ws.send(json.dumps(dict(type="user.stop", payload=dict(reason="test"))))
    while True:
        result = json.loads(ws.recv(timeout=8))
        if result["type"] == "robot.stop":
            assert not result["payload"]["resources"]
            print("robot.stop OK")
            break
