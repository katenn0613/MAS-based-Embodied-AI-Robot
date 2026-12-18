"""Verify a persistent WS session with simulated body acknowledgements."""

import argparse
import json
import os
import time

from websockets.sync.client import connect

parser = argparse.ArgumentParser()
parser.add_argument("--url", default="ws://127.0.0.1:8000/ws")
parser.add_argument("--seconds", type=int, default=1800)
args = parser.parse_args()
commands = ["前进20厘米", "向左转90度", "后退半米", "向右转45度", "转身"]
with connect(args.url, proxy=None) as ws:
    first = json.loads(ws.recv(timeout=10))
    if first["type"] == "auth.required":
        ws.send(os.environ["ACCESS_PASSPHRASE"])
        first = json.loads(ws.recv(timeout=10))
    assert first["type"] == "session.ready"
    start = time.monotonic()
    times = []
    for index in range(31):
        time.sleep(max(0, start + args.seconds * index / 30 - time.monotonic()))
        sent = time.monotonic()
        ws.send(json.dumps(dict(type="user.text", payload=dict(text=commands[index % 5]))))
        while True:
            msg = json.loads(ws.recv(timeout=5))
            p = msg["payload"]
            if msg["type"] == "robot.command":
                times.append(round((time.monotonic() - sent) * 1000, 2))
                assert p["action"]["type"] in ("move", "rotate")
                ws.send(
                    json.dumps(
                        dict(
                            type="action.feedback",
                            payload=dict(
                                action_id=p["action_id"],
                                task_id=p["task_id"],
                                status="completed",
                                state_source="simulated",
                                result={},
                            ),
                        )
                    )
                )
            if msg["type"] == "dashboard.update" and p["event"]["type"] == "action.completed":
                assert p["world_state"]["locks"] == {}
                break
        print(
            index + 1, "elapsed_s", round(time.monotonic() - start, 2), "max_ms", max(times), flush=True
        )
