import base64
import time
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

from backend.config import GESTURES, ROBOT, Language


def uid(prefix):
    return f"{prefix}_{uuid4().hex}"


def now_ms():
    return time.time_ns() // 1_000_000


class Strict(BaseModel):
    model_config = ConfigDict(
        extra="forbid", strict=True, allow_inf_nan=False, str_strip_whitespace=True
    )


class Event(Strict):
    version: Literal["1.0"] = "1.0"
    event_id: str = Field(default_factory=lambda: uid("evt"))
    timestamp_ms: int = Field(default_factory=now_ms)
    session_id: str
    task_id: str = ""
    correlation_id: str = ""
    source: str
    type: str
    priority: int = Field(50, ge=0, le=100)
    payload: dict = Field(default_factory=dict)


class Move(Strict):
    type: Literal["move"]
    distance_m: float = Field(ge=-ROBOT["max_distance_m"], le=ROBOT["max_distance_m"])
    speed_mps: float = Field(0.25, ge=ROBOT["min_speed_mps"], le=ROBOT["max_speed_mps"])


class Rotate(Strict):
    type: Literal["rotate"]
    angle_deg: float = Field(ge=-ROBOT["max_rotation_deg"], le=ROBOT["max_rotation_deg"])


class Gesture(Strict):
    type: Literal["gesture"]
    gesture_id: Literal["idle", "wave", "cheer", "shrug", "sad", "comfort"]


Emotion = Literal["neutral", "happy", "curious", "sad", "concerned", "speaking"]


class Expression(Strict):
    type: Literal["expression"]
    name: Emotion


class Speech(Strict):
    type: Literal["speech"]
    text: str = Field(min_length=1, max_length=240)
    language: Language


def resources(action):
    if isinstance(action, Gesture):
        return set(GESTURES[action.gesture_id]["resources"])
    return {{"speech": "speaker", "expression": "face"}.get(action.type, "base")}


AtomicAction = Annotated[Move | Rotate | Gesture | Expression | Speech, Field(discriminator="type")]


class Parallel(Strict):
    type: Literal["parallel"]
    actions: list[AtomicAction] = Field(min_length=1, max_length=5)

    @model_validator(mode="after")
    def check_overlap(self):
        used = set()
        for action in self.actions:
            if used.intersection(resources(action)):
                raise ValueError("parallel resource conflict")
            used.update(resources(action))
        return self


class ActionPlan(Strict):
    intent: str = Field(min_length=1, max_length=80)
    emotion: Emotion = "neutral"
    detected_objects: list[Annotated[str, Field(max_length=80)]] = Field(
        default_factory=list, max_length=32
    )
    scene_summary: str = Field("", max_length=500)
    actions: list[AtomicAction | Parallel] = Field(min_length=1, max_length=12)


class ProactiveObservation(Strict):
    should_react: bool = False
    intent: str = Field("observe", min_length=1, max_length=80)
    emotion: Emotion = "neutral"
    detected_objects: list[Annotated[str, Field(max_length=80)]] = Field(
        default_factory=list, max_length=32
    )
    scene_summary: str = Field("", max_length=500)
    actions: list[AtomicAction | Parallel] = Field(default_factory=list, max_length=6)

    def to_action_plan(self) -> ActionPlan | None:
        if not self.should_react or not self.actions:
            return None
        return ActionPlan(
            intent=self.intent,
            emotion=self.emotion,
            detected_objects=self.detected_objects,
            scene_summary=self.scene_summary,
            actions=self.actions,
        )


class Pose(Strict):
    x_m: float = 0
    y_m: float = 0
    heading_deg: float = 0


class Sensor(Strict):
    pose: Pose
    obstacle_ahead: bool = False
    obstacle_distance_m: float | None = Field(None, ge=0)
    state_source: Literal["virtual", "simulated"] = "virtual"


class WorldState(Sensor):
    pose: Pose = Field(default_factory=Pose)
    observed_at_ms: int | None = None
    detected_objects: list[str] = Field(default_factory=list)
    scene_summary: str = ""
    recent_scenes: list[str] = Field(default_factory=list)
    camera_active: bool = False
    person_present: bool = False
    last_gesture: str = "none"
    vision_budget_used: int = 0
    vision_budget_limit: int = 60
    locks: dict[str, str] = Field(default_factory=dict)
    route: str = "idle"


class UserInput(Strict):
    text: str = Field(min_length=1, max_length=600)
    language: Language | None = None
    asr_latency_ms: int | None = Field(None, ge=0, le=600000)


class AudioInterim(Strict):
    text: str = Field(min_length=1, max_length=600)
    language: Language | None = None


class BargeIn(Strict):
    text: str = Field("", max_length=200)
    reason: str = Field("barge_in", max_length=80)


class Stop(Strict):
    reason: str = Field("user", max_length=80)


class LocalVision(Strict):
    person_present: bool = False
    motion_score: float = Field(0.0, ge=0, le=1)
    focus_x: float = Field(0.0, ge=-1, le=1)
    focus_y: float = Field(0.0, ge=-1, le=1)
    gesture: Literal["none", "Open_Palm", "Thumb_Up", "Victory", "Pointing_Up", "Closed_Fist"] = (
        "none"
    )
    detector: Literal["mediapipe", "canvas"] = "canvas"


class Frame(Strict):
    request_id: str = Field(min_length=1, max_length=80)
    image_b64: str = Field(max_length=500000)
    width: int = Field(ge=1, le=512)
    height: int = Field(ge=1, le=512)
    trigger: Literal["manual", "auto", "cue", "proactive"]

    @model_validator(mode="after")
    def jpeg(self):
        raw = base64.b64decode(self.image_b64, validate=True)
        if not raw.startswith(b"\xff\xd8\xff") or not raw.endswith(b"\xff\xd9"):
            raise ValueError("JPEG expected")
        return self


class Feedback(Strict):
    task_id: str = Field(max_length=80)
    action_id: str = Field(max_length=80)
    status: Literal["accepted", "running", "completed", "failed", "cancelled", "timeout"]
    state_source: Literal["virtual", "simulated"] = "virtual"
    result: dict = Field(default_factory=dict)


class ConfigUpdate(Strict):
    language: Language | None = None
    offline_mode: bool | None = None
    virtual_obstacle_enabled: bool | None = None
    live_voice_enabled: bool | None = None
    wake_word_enabled: bool | None = None
    barge_in_enabled: bool | None = None
    live_vision_enabled: bool | None = None
    camera_active: bool | None = None


class Message(Strict):
    type: str
    payload: dict = Field(default_factory=dict)


INPUTS = {
    "user.text": UserInput,
    "user.speech": UserInput,
    "audio.interim": AudioInterim,
    "audio.barge_in": BargeIn,
    "user.stop": Stop,
    "vision.local": LocalVision,
    "vision.frame": Frame,
    "vision.error": Stop,
    "sensor.update": Sensor,
    "action.feedback": Feedback,
    "config.update": ConfigUpdate,
}
ATOMIC = TypeAdapter(AtomicAction)
