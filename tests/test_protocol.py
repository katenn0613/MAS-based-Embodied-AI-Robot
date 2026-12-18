import pytest
from pydantic import ValidationError

from backend.core.schemas import ActionPlan, Frame


@pytest.mark.parametrize(
    "action",
    [
        dict(type="move", distance_m=2.01),
        dict(type="move", distance_m=-2.1),
        dict(type="move", distance_m=True),
        dict(type="move", distance_m="1"),
        dict(type="move", distance_m=float("nan")),
        dict(type="move", distance_m=1, speed_mps=0.51),
        dict(type="move", distance_m=1, speed_mps=0.04),
        dict(type="move", distance_m=0, extra=1),
        dict(type="rotate", angle_deg=361),
        dict(type="rotate", angle_deg=-361),
        dict(type="expression", name="angry"),
        dict(type="gesture", gesture_id="invalid"),
        dict(type="speech", text=" ", language="zh-CN"),
        dict(type="speech", text="a" * 241, language="zh-CN"),
        dict(type="speech", text="hi", language="en"),
        dict(type="parallel", actions=[]),
        dict(
            type="parallel", actions=[dict(type="rotate", angle_deg=45), dict(type="move", distance_m=1)]
        ),
        dict(type="parallel", actions=[dict(type="gesture", gesture_id=g) for g in ["wave", "sad"]]),
        dict(
            type="parallel", actions=[dict(type="parallel", actions=[dict(type="move", distance_m=1)])]
        ),
        dict(type="unknown"),
    ],
)
def test_bad_action(action):
    with pytest.raises(ValidationError):
        ActionPlan(intent="demo", actions=[action])


def test_valid_limits():
    plan = ActionPlan(
        intent="test",
        actions=[
            dict(type="move", distance_m=-2),
            dict(type="move", distance_m=2, speed_mps=0.5),
            dict(type="rotate", angle_deg=-360),
        ],
    )
    assert plan.actions[0].speed_mps == 0.25
    assert ActionPlan.model_validate_json(plan.model_dump_json()) == plan


@pytest.mark.parametrize("data", ["", "/9s=", "notBase64"])
def test_frame(data):
    with pytest.raises(ValidationError):
        Frame(width=512, height=360, image_b64=data, trigger="manual", request_id="x")
