import json

import pytest

from backend.config import Settings
from backend.core.schemas import Feedback
from backend.core.session import SessionRuntime
from tests.scenarios import CASES


@pytest.fixture
async def session(tmp_path):
    out = []
    rt = SessionRuntime(Settings(log_dir=tmp_path, deepseek_api_key=""), lambda t, p: out.append((t, p)))
    rt.out = out
    yield rt
    await rt.close()
    assert not rt.world.locks
    assert not rt.body.timers


def commands(rt):
    return [p for t, p in rt.out if t == "robot.command"]


def complete(rt, p, status="completed"):
    rt.coordinator.feedback(Feedback(**{k: p[k] for k in ("task_id", "action_id")}, status=status))


async def test_stop_and_stale_feedback(session):
    rt = session
    rt.input("先挥手然后前进")
    rt.input("左转")
    assert set(rt.world.locks) == {"face", "right_arm", "speaker", "base"}
    rt.input("停下")
    assert not rt.world.locks
    assert not rt.coordinator.running
    assert [p for t, p in rt.out if t == "robot.stop"][-1]["resources"] == []
    for item in commands(rt):
        complete(rt, item)
    assert len(commands(rt)) == 4
    rt.input("欢呼")
    assert "left_arm" in rt.world.locks


async def test_preempt_and_reject_lower(session):
    rt = session
    rt.input("前进")
    old = commands(rt)[0]
    rt.coordinator.submit(rt.s1.match("后退"), 50)
    assert commands(rt) == [old]
    rt.input("右转")
    assert [t for t, p in rt.out if t.startswith("robot.")] == [
        "robot.command",
        "robot.stop",
        "robot.command",
    ]
    complete(rt, old)
    assert rt.world.locks["base"] == commands(rt)[1]["action_id"]
    rt.coordinator.timeout(rt.world.locks["base"])
    assert rt.world.locks == {}


async def test_obstacle_preserves_peers(session):
    rt = session
    rt.input("前进")
    rt.input("你好")
    rt.receive(json.dumps(dict(type="config.update", payload=dict(virtual_obstacle_enabled=True))))
    assert set(rt.world.locks) == {"face", "right_arm", "speaker"}
    assert [p["resources"] for t, p in rt.out if t == "robot.stop"] == [["base"]]
    assert len(commands(rt)) == 4
    complete(rt, commands(rt)[3])
    assert "障碍物" in commands(rt)[4]["action"]["text"]
    rt.input("后退")
    assert commands(rt)[-1]["action"]["distance_m"] < 0
    rt.input("前进")
    assert len(commands(rt)) == 6
    assert "base" in rt.world.locks


async def test_error_aborts_sequence(session):
    rt = session
    rt.input("先左转再后退")
    complete(rt, commands(rt)[0], "failed")
    assert len(commands(rt)) == 1 and not rt.world.locks


async def test_parallel_barrier(session):
    rt = session
    rt.input("先挥手然后转身")
    batch = commands(rt)
    for p in batch[:2]:
        complete(rt, p)
        complete(rt, p)
    assert commands(rt) == batch
    complete(rt, batch[2])
    assert commands(rt)[3]["action"]["angle_deg"] == 180


async def test_speech_lock_and_stop_exemption(session):
    rt = session
    rt.input("挥手")
    rt.input("左转", speech=True)
    assert len(commands(rt)) == 3
    rt.settings.rate_limit_per_min = 1
    rt.input("前进")
    rt.input("左转")
    assert len(commands(rt)) == 4
    rt.input("停止", speech=True)
    assert not rt.world.locks


@pytest.mark.parametrize("text,expected", CASES)
async def test_ten_offline_sequences(session, text, expected):
    rt = session
    rt.input(text)
    seen = []
    cursor = 0
    while rt.world.locks:
        items = commands(rt)[cursor:]
        assert items and cursor < 10
        cursor += len(items)
        for p in items:
            a = p["action"]
            for key in ["angle_deg", "distance_m", "gesture_id"]:
                if key in a:
                    seen.append(a[key])
            complete(rt, p)
    assert seen == expected


async def test_conflict_interrupts_only_needed_resource(session):
    rt = session
    rt.input("欢呼")
    rt.coordinator.submit(rt.s1.match("左转"), 30)
    rt.coordinator.submit(rt.s1.match("右转"), 80)
    assert set(rt.world.locks) == {"face", "left_arm", "right_arm", "base", "speaker"}
    assert [p["resources"] for t, p in rt.out if t == "robot.stop"] == [["base"]]
    assert commands(rt)[-1]["action"]["angle_deg"] == -90


async def test_obstacle_leaves_reverse_and_rotation_alone(session):
    for instruction in ("后退", "左转"):
        session.input(instruction)
        aid = session.world.locks["base"]
        session.receive('{"type":"sensor.update","payload":{"pose":{},"obstacle_ahead":true}}')
        assert session.world.locks["base"] == aid
        session.receive('{"type":"sensor.update","payload":{"pose":{},"obstacle_ahead":false}}')


async def test_invalid_does_not_cancel_active(session):
    session.input("前进")
    active = session.world.locks.copy()
    session.input("前进999米")
    session.input("后退-1米")
    assert session.world.locks == active
    assert len(commands(session)) == 1
