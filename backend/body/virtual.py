import asyncio
from collections import deque

from backend.config import GESTURES, ROBOT
from backend.core.schemas import now_ms

from .base import BodyAdapter


class VirtualBodyAdapter(BodyAdapter):
    def __init__(self, send):
        self.send = send
        self.timers = {}
        self.recent = deque(maxlen=512)

    def get_capabilities(self):
        return {**ROBOT, "gestures": GESTURES}

    def dispatch(self, task_id, action_id, action, on_timeout):
        if action_id in self.timers or action_id in self.recent:
            return
        seconds = 5
        if action.type == "move":
            seconds += abs(action.distance_m) / action.speed_mps
        elif action.type == "rotate":
            seconds += abs(action.angle_deg) / ROBOT["rotation_dps"]
        elif action.type == "speech":
            seconds += 4 + len(action.text) * 0.4
        self.timers[action_id] = asyncio.get_running_loop().call_later(seconds, on_timeout, action_id)
        self.send(
            "robot.command",
            dict(
                task_id=task_id,
                action_id=action_id,
                action=action.model_dump(),
                expires_at_ms=now_ms() + int(seconds * 1000),
            ),
        )

    def finish(self, action_id):
        self.timers.pop(action_id).cancel()
        self.recent.append(action_id)

    def stop(self, reason, resources):
        self.send("robot.stop", {"reason": reason, "resources": sorted(resources)})
