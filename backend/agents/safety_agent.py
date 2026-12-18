from backend.core.agent import BaseAgent
from backend.core.schemas import ATOMIC, Move


class SafetyAgent(BaseAgent):
    name = "safety"

    def __init__(self, bus, world):
        super().__init__(bus)
        self.world = world
        bus.on("sensor.obstacle", self.obstacle)

    def obstacle(self, event):
        self.bus.emit(self.name, "safety.stop", {"reason": "obstacle"}, priority=90)

    def blocked(self, action):
        ATOMIC.validate_python(action.model_dump())
        return isinstance(action, Move) and action.distance_m > 0 and self.world.obstacle_ahead

    def emergency(self, reason):
        self.bus.emit(self.name, "safety.stop", {"reason": reason}, priority=100)
