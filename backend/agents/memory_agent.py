from collections import deque

from backend.core.agent import BaseAgent


class MemoryAgent(BaseAgent):
    name = "memory"

    def __init__(self, bus):
        super().__init__(bus)
        self.turns = deque(maxlen=5)
        self.current = ""

    def remember(self, text, plan):
        self.status("running")
        self.current = plan.intent
        self.turns.append({"input": text, "plan": plan.model_dump()})
        self.status("idle")
