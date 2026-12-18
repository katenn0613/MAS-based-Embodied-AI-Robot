import asyncio
import base64
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from backend.config import Settings
from backend.core.schemas import ActionPlan, ProactiveObservation
from backend.core.session import SessionRuntime
from backend.providers.llm.deepseek import DeepSeekProvider

JPEG = base64.b64encode(b"\xff\xd8\xff\xe0\xff\xd9").decode()
VISION_PLAN = ActionPlan(
    intent="see",
    detected_objects=["水杯"],
    scene_summary="用户拿着水杯",
    actions=[dict(type="speech", text="你手里是一个水杯。", language="zh-CN")],
)


def completion(text):
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=text))])


@pytest.fixture
async def rt(tmp_path):
    provider = AsyncMock()
    provider.plan.return_value = VISION_PLAN
    provider.plan_proactive.return_value = ProactiveObservation(
        should_react=False,
        detected_objects=["水杯"],
        scene_summary="桌面静止",
        actions=[],
    )
    out = []
    settings = Settings(
        log_dir=tmp_path,
        vision_live_min_interval_sec=0.1,
        vision_live_max_per_min=10,
        vision_live_max_per_session=2,
        vision_fresh_cache_ms=2500,
    )
    session = SessionRuntime(settings, lambda t, p: out.append((t, p)), provider)
    session.out = out
    yield session
    await session.close()


async def test_wake_word_pure_and_combined(rt):
    rt.input("嘿，机器人", speech=True)
    assert rt.s2.provider.plan.await_count == 0
    cmds = [p["action"] for t, p in rt.out if t == "robot.command"]
    assert any(c["type"] == "speech" and "我在" in c["text"] for c in cmds)

    # Complete previous wake actions before next speech turn (otherwise echo lock suppresses it)
    rt.coordinator.safety.emergency("user")
    rt.out.clear()
    rt.input("嘿，机器人，左转90度", speech=True)
    assert rt.s2.provider.plan.await_count == 0
    cmds = [p["action"] for t, p in rt.out if t == "robot.command"]
    assert any(c["type"] == "rotate" and c["angle_deg"] == 90 for c in cmds)


async def test_audio_cue_prefetch_and_cache_reuse(rt):
    rt.receive(json.dumps({"type": "config.update", "payload": {"camera_active": True}}))
    rt.receive(json.dumps({"type": "audio.interim", "payload": {"text": "帮我看看手里"}}))
    captures = [p for t, p in rt.out if t == "camera.capture"]
    assert len(captures) == 1
    assert captures[0]["reason"] == "cue"

    rt.receive(
        json.dumps(
            {
                "type": "vision.frame",
                "payload": {
                    "request_id": captures[0]["request_id"],
                    "image_b64": JPEG,
                    "width": 512,
                    "height": 320,
                    "trigger": "cue",
                },
            }
        )
    )
    rt.input("帮我看看手里是什么", speech=True)
    await rt.planning
    assert len([p for t, p in rt.out if t == "camera.capture"]) == 1
    assert rt.vision.cache_hits == 1
    rt.s2.provider.plan.assert_awaited_once()
    assert rt.s2.provider.plan.call_args.args[3] == JPEG


async def test_context_vision_cue_depends_on_camera_active(rt):
    assert rt.audio.detect_vision_cue("这个颜色好看不", camera_active=False) is None
    assert rt.audio.detect_vision_cue("这个颜色好看不", camera_active=True) == "context"


async def test_proactive_vision_budget_backoff_and_react(rt):
    rt.receive(
        json.dumps(
            {
                "type": "config.update",
                "payload": {"camera_active": True, "live_vision_enabled": True},
            }
        )
    )
    assert rt.board.ttl_ms == 30000

    # 1st proactive frame: should_react=False -> updates WorldState quietly, no robot.command
    rt.receive(
        json.dumps(
            {
                "type": "vision.frame",
                "payload": {
                    "request_id": "p1",
                    "image_b64": JPEG,
                    "width": 320,
                    "height": 240,
                    "trigger": "proactive",
                },
            }
        )
    )
    await rt.ambient_task
    acks = [p for t, p in rt.out if t == "vision.ack"]
    assert acks[-1]["accepted"] is True
    assert acks[-1]["reacted"] is False
    assert acks[-1]["cooldown_ms"] == 200  # backed off from 100ms
    assert acks[-1]["budget_used"] == 1
    assert rt.world.scene_summary == "桌面静止"
    assert not any(t == "robot.command" for t, _ in rt.out)

    # Immediate frame during cooldown is skipped
    rt.receive(
        json.dumps(
            {
                "type": "vision.frame",
                "payload": {
                    "request_id": "p_cool",
                    "image_b64": JPEG,
                    "width": 320,
                    "height": 240,
                    "trigger": "proactive",
                },
            }
        )
    )
    acks = [p for t, p in rt.out if t == "vision.ack"]
    assert acks[-1]["accepted"] is False
    assert acks[-1]["reason"] == "cooldown"

    # Wait past cooldown, return should_react=True
    await asyncio.sleep(0.22)
    rt.s2.provider.plan_proactive.return_value = ProactiveObservation(
        should_react=True,
        intent="proactive_observe",
        emotion="curious",
        detected_objects=["苹果"],
        scene_summary="用户举起一个红苹果",
        actions=[dict(type="speech", text="你拿了一个苹果呀！", language="zh-CN")],
    )
    rt.receive(
        json.dumps(
            {
                "type": "vision.frame",
                "payload": {
                    "request_id": "p2",
                    "image_b64": JPEG,
                    "width": 320,
                    "height": 240,
                    "trigger": "proactive",
                },
            }
        )
    )
    await rt.ambient_task
    acks = [p for t, p in rt.out if t == "vision.ack"]
    assert acks[-1]["accepted"] is True
    assert acks[-1]["reacted"] is True
    assert acks[-1]["budget_used"] == 2
    assert any(t == "robot.command" for t, _ in rt.out)
    assert rt.world.recent_scenes == ["桌面静止", "用户举起一个红苹果"]

    # Clear locks and try a 3rd proactive frame -> blocked by session_limit=2
    rt.coordinator.safety.emergency("user")
    await asyncio.sleep(0.12)
    rt.receive(
        json.dumps(
            {
                "type": "vision.frame",
                "payload": {
                    "request_id": "p3",
                    "image_b64": JPEG,
                    "width": 320,
                    "height": 240,
                    "trigger": "proactive",
                },
            }
        )
    )
    acks = [p for t, p in rt.out if t == "vision.ack"]
    assert acks[-1]["accepted"] is False
    assert acks[-1]["reason"] == "session_limit"


async def test_proactive_never_interrupts_user_and_user_cancels_proactive(rt):
    rt.receive(
        json.dumps(
            {
                "type": "config.update",
                "payload": {"camera_active": True, "live_vision_enabled": True},
            }
        )
    )

    async def slow_proactive(*args):
        await asyncio.sleep(10)
        return ProactiveObservation()

    rt.s2.provider.plan_proactive.side_effect = slow_proactive
    rt.receive(
        json.dumps(
            {
                "type": "vision.frame",
                "payload": {
                    "request_id": "p_slow",
                    "image_b64": JPEG,
                    "width": 320,
                    "height": 240,
                    "trigger": "proactive",
                },
            }
        )
    )
    ambient = rt.ambient_task
    await asyncio.sleep(0)
    assert ambient and not ambient.done()

    # User explicit input cancels ambient task immediately
    rt.input("左转90度")
    await asyncio.gather(ambient, return_exceptions=True)
    assert ambient.cancelled()

    # While robot has active lock (base), new proactive frame is skipped as busy
    rt.receive(
        json.dumps(
            {
                "type": "vision.frame",
                "payload": {
                    "request_id": "p_busy",
                    "image_b64": JPEG,
                    "width": 320,
                    "height": 240,
                    "trigger": "proactive",
                },
            }
        )
    )
    acks = [p for t, p in rt.out if t == "vision.ack"]
    assert acks[-1]["accepted"] is False
    assert acks[-1]["reason"] == "busy"


async def test_local_gesture_system1_reflex_and_barge_in(rt):
    rt.receive(
        json.dumps(
            {
                "type": "config.update",
                "payload": {"camera_active": True, "live_vision_enabled": True},
            }
        )
    )
    rt.receive(
        json.dumps(
            {
                "type": "vision.local",
                "payload": {
                    "person_present": True,
                    "motion_score": 0.1,
                    "focus_x": 0.2,
                    "focus_y": -0.1,
                    "gesture": "Open_Palm",
                    "detector": "mediapipe",
                },
            }
        )
    )
    assert rt.s2.provider.plan.await_count == 0
    assert "speaker" in rt.world.locks
    cmds = [p["action"] for t, p in rt.out if t == "robot.command"]
    assert any(c["type"] == "gesture" and c["gesture_id"] == "wave" for c in cmds)

    # Voice barge-in interrupts ongoing speech without triggering emergency stop
    rt.receive(
        json.dumps({"type": "audio.barge_in", "payload": {"text": "等一下", "reason": "voice_barge_in"}})
    )
    assert "speaker" not in rt.world.locks
    assert any(t == "robot.stop" for t, _ in rt.out)


async def test_deepseek_plan_proactive(tmp_path):
    provider = DeepSeekProvider(Settings(deepseek_api_key="test", log_dir=tmp_path))
    obs = ProactiveObservation(
        should_react=True,
        intent="proactive_observe",
        emotion="curious",
        detected_objects=["手机"],
        scene_summary="用户拿起手机",
        actions=[dict(type="speech", text="你在看手机吗？", language="zh-CN")],
    )
    create = AsyncMock(return_value=completion(obs.model_dump_json()))
    provider.client.chat.completions.create = create
    try:
        result = await provider.plan_proactive("zh-CN", {"world": {}}, JPEG)
        assert result == obs
        kwargs = create.call_args.kwargs
        assert kwargs["max_tokens"] == 320
        assert kwargs["response_format"] == {"type": "json_object"}
    finally:
        await provider.close()
