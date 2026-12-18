import asyncio

from backend.core.agent import BaseAgent
from backend.core.schemas import uid


class VisionAgent(BaseAgent):
    name = "vision"

    def __init__(self, bus, send, board):
        super().__init__(bus)
        self.send, self.board = send, board
        self.pending = None
        self.request_id = None

    async def capture(self, turn):
        self.status("running")
        self.pending = asyncio.get_running_loop().create_future()
        self.request_id = uid("frame")
        data = dict(request_id=self.request_id, reason="vision")
        self.bus.emit(self.name, "vision.requested", data, correlation_id=turn)
        self.send("camera.capture", data)
        try:
            return await asyncio.wait_for(self.pending, timeout=4)
        finally:
            self.pending = None
            self.status("idle")

    def receive(self, frame):
        if (
            self.pending
            and not self.pending.done()
            and (not frame or frame.request_id == self.request_id)
        ):
            self.pending.set_result(frame.image_b64 if frame else None)

    def expire(self):
        self.board.snapshot()
        self.bus.emit(self.name, "vision.expired")

    def observe(self, plan, turn):
        self.board.observe(plan)
        self.bus.emit(
            self.name,
            "vision.updated",
            {"objects": plan.detected_objects, "summary": plan.scene_summary},
            correlation_id=turn,
        )
