"""Match physical-camera trials in an exported JSONL against ordered object labels."""

import argparse
import json
from pathlib import Path


def score(events, labels):
    trials = {}
    for event in events:
        turn = event["correlation_id"]
        payload = event["payload"]
        if event["type"] == "intent.detected" and payload.get("needs_vision"):
            trials[turn] = {"objects": [], "startup_ms": None}
        if turn not in trials:
            continue
        if event["type"] == "vision.updated":
            trials[turn]["objects"] = payload["objects"]
        if event["type"] == "action.started" and trials[turn]["startup_ms"] is None:
            trials[turn]["startup_ms"] = payload["startup_ms"]
    if len(trials) != len(labels):
        raise ValueError(f"Expected {len(labels)} vision inputs, got {len(trials)}")
    for row, expected in zip(trials.values(), labels, strict=True):
        names = {name.strip().casefold() for name in row["objects"]}
        row["expected"] = expected
        row["hit"] = any(option.strip().casefold() in names for option in expected.split("|"))
    return list(trials.values())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("log", type=Path)
    parser.add_argument("--labels", type=Path, default=Path("docs/vision_labels.txt"))
    args = parser.parse_args()
    labels = [s.strip() for s in args.labels.read_text().splitlines() if s.strip()]
    with args.log.open(encoding="utf8") as f:
        rows = score(map(json.loads, f), labels)
    for row in rows:
        print(json.dumps(row, ensure_ascii=False))
    print("Detected", sum(r["hit"] for r in rows), "/", len(rows))
    print(
        "Correct with command <=5s",
        sum(r["hit"] and r["startup_ms"] is not None and r["startup_ms"] <= 5000 for r in rows),
        "/",
        len(rows),
    )
