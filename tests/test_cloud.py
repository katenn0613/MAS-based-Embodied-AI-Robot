import asyncio
import base64
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from backend.config import Settings
from backend.core.schemas import ActionPlan
from backend.core.session import SessionRuntime
from backend.providers.llm.deepseek import DeepSeekProvider

JPEG = base64.b64encode(b"\xff\xd8\xff\xe0\xff\xd9").decode()
PLAN = ActionPlan(
    intent="see",
    detected_objects=["水杯"],
    scene_summary="桌上有水杯",
    actions=[dict(type="speech", text="我看到了一个水杯", language="zh-CN")],
)


def completion(text):
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=text))])


async def test_json_retry_and_vision(tmp_path):
    provider = DeepSeekProvider(Settings(deepseek_api_key="test", log_dir=tmp_path))
    create = AsyncMock(
        side_effect=[
            completion("  "),
            completion(PLAN.model_dump_json()),
            completion(" "),
            completion(""),
        ]
    )
    provider.client.chat.completions.create = create
    try:
        assert await provider.plan("这是什么", "zh-CN", {}, JPEG) == PLAN
        assert create.await_count == 2
        request = create.call_args.kwargs
        assert request["messages"][1]["content"][1]["image_url"]["url"].endswith(JPEG)
        assert "JSON" in request["messages"][0]["content"]
        assert request["response_format"] == {"type": "json_object"}
        assert request["max_tokens"] == 1024
        with pytest.raises(ValueError):
            await provider.plan("问答", "zh-CN", {})
        assert create.await_count == 4
    finally:
        await provider.close()


@pytest.fixture
async def cloud(tmp_path):
    provider = AsyncMock()
    provider.plan.return_value = PLAN
    output = []
    rt = SessionRuntime(Settings(log_dir=tmp_path), lambda t, p: output.append((t, p)), provider)
    rt.out = output
    yield rt
    await rt.close()


async def test_one_shot_vision(cloud):
    rt = cloud
    rt.input("我手里拿的是什么？")
    await asyncio.sleep(0)
    request = next(p for t, p in rt.out if t == "camera.capture")
    frame = dict(image_b64=JPEG, width=512, height=320, trigger="auto")
    for key in ["old", request["request_id"]]:
        rt.receive(json.dumps(dict(type="vision.frame", payload=dict(**frame, request_id=key))))
    await rt.planning
    rt.s2.provider.plan.assert_awaited_once()
    assert rt.s2.provider.plan.call_args.args[3] == JPEG
    assert rt.world.detected_objects == ["水杯"]
    assert {"llm_ms", "startup_ms", "vision_ms"} <= rt.metrics.keys()
    await rt.bus.drain()
    assert JPEG not in rt.bus.path.read_text()


async def test_offline_cancels_wait_for_frame(cloud):
    cloud.input("这是什么")
    await asyncio.sleep(0)
    cloud.receive('{"type":"config.update","payload":{"offline_mode":true}}')
    await asyncio.sleep(0.01)
    assert not cloud.vision.pending
    assert cloud.s2.provider.plan.await_count == 0
    assert not cloud.world.locks


async def test_stop_discards_late_result(cloud):
    async def slow(*args):
        try:
            await asyncio.sleep(60)
        except asyncio.CancelledError:
            return PLAN

    cloud.s2.provider.plan.side_effect = slow
    cloud.input("安慰我一下")
    task = cloud.planning
    await asyncio.sleep(0)
    cloud.input("停止")
    await task
    assert not cloud.world.locks
    assert not any(t == "robot.command" for t, p in cloud.out)


async def test_provider_failure_has_safe_fallback(cloud):
    cloud.s2.provider.plan.side_effect = TimeoutError()
    cloud.input("安慰我一下")
    await cloud.planning
    assert cloud.world.route == "offline"
    assert not cloud.offline
    assert "base" not in cloud.world.locks
    for i in range(7):
        cloud.input(f"前进{i}厘米")
    assert len(cloud.memory.turns) == 5
    assert cloud.memory.turns[0]["input"] == "前进2厘米"


async def test_ttl_expiry_event_and_latencies(cloud):
    cloud.board.ttl_ms = 20
    cloud.input("这是什么", speech=True, asr=134, image=JPEG)
    await cloud.planning
    assert cloud.board.state.detected_objects == ["水杯"]
    await asyncio.sleep(0.08)
    assert cloud.board.state.detected_objects == []
    await cloud.bus.drain()
    events = [json.loads(row) for row in cloud.bus.path.read_text().splitlines()]
    assert any(e["type"] == "vision.expired" for e in events)
    metrics = next(e["payload"] for e in events if e["type"] == "planning.completed")
    assert metrics["asr_ms"] == 134 and metrics["llm_ms"] >= 0 and metrics["vision_ms"] >= 0
