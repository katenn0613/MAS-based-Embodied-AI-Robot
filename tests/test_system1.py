import pytest

from backend.agents.system1_agent import STOP, VISION, System1Agent
from tests.scenarios import SIMPLE

rules = System1Agent(None)


@pytest.mark.parametrize("text,expected", SIMPLE)
def test_twenty_commands(text, expected):
    plan = rules.match(text)
    action = plan.actions[0]
    if isinstance(expected, str):
        face, gesture, speech = action.actions
        assert gesture.gesture_id == expected and face.name == plan.emotion
        assert speech.language == "zh-CN"
    elif isinstance(expected, int):
        assert action.angle_deg == expected
    else:
        assert action.distance_m == expected


@pytest.mark.parametrize("text", ["这是什么", "我手里拿的是什么", "识别一下", "look at this", "これ何"])
def test_vision(text):
    assert VISION.search(text)
    assert rules.match(text) is None


@pytest.mark.parametrize("text", ["别动", "请停下", "急停", "stop", "止まって"])
def test_stop(text):
    assert STOP.search(text)


@pytest.mark.parametrize("text,lang", [("hello", "en-US"), ("手を振って", "ja-JP")])
def test_languages(text, lang):
    assert rules.match(text, lang).actions[0].actions[2].language == lang


def test_no_partial_or_negated_commands():
    assert rules.match("不要前进") is None
    assert rules.fallback("先前进，再念一首诗", "zh-CN").intent == "offline"
    assert rules.match("先前进，然后挥手") is None


@pytest.mark.parametrize(
    "text", ["我的右手", "不要左转", "这个词 right 怎么用", "向前倾", "where do I turn left?"]
)
def test_motion_requires_explicit_request(text):
    assert rules.match(text) is None


@pytest.mark.parametrize(
    "text,key,value",
    [
        ("前进 20 厘米", "distance_m", 0.2),
        ("前進 20 cm", "distance_m", 0.2),
        ("Forward 20 cm", "distance_m", 0.2),
        ("Left 90°", "angle_deg", 90),
        ("左に 90°", "angle_deg", 90),
        ("Please turn right 30 degrees", "angle_deg", -30),
        ("请向前移动20厘米。", "distance_m", 0.2),
    ],
)
def test_ui_commands(text, key, value):
    assert getattr(rules.match(text).actions[0], key) == value


@pytest.mark.parametrize(
    "text,gesture", [("我今天实验数据跑崩了，能安慰我一下吗？", "comfort"), ("做个难过的表情", "sad")]
)
def test_emotion_rehearsal(text, gesture):
    assert rules.match(text) is None
    assert rules.fallback(text, "zh-CN").actions[0].actions[1].gesture_id == gesture
