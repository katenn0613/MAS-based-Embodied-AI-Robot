import json

from backend.core.event_bus import EventBus
from backend.core.schemas import ActionPlan
from backend.core.world_state import StateBoard


async def test_scoped_events_and_disk(tmp_path):
    bus = EventBus("a", tmp_path)
    other = EventBus("b", tmp_path)
    seen = []
    bus.on("speech.recognized", seen.append)
    first = bus.emit("audio", "speech.recognized", {"text": "挥手"}, correlation_id="t")
    second = bus.emit("system1", "intent.detected")
    other.emit("audio", "speech.recognized")
    await bus.drain()
    await other.drain()
    assert seen == [first]
    assert [json.loads(row) for row in bus.path.read_text().splitlines()] == [
        first.model_dump(),
        second.model_dump(),
    ]
    assert first.event_id != second.event_id
    assert first.timestamp_ms <= second.timestamp_ms
    assert first.session_id == "a"


def test_vision_expiry():
    board = StateBoard()
    board.observe(
        ActionPlan(
            intent="see",
            detected_objects=["杯子"],
            scene_summary="桌上",
            actions=[dict(type="expression", name="happy")],
        )
    )
    assert board.snapshot()["detected_objects"] == ["杯子"]
    board.state.observed_at_ms -= 15000
    assert not board.snapshot()["scene_summary"]
    assert not board.state.detected_objects
