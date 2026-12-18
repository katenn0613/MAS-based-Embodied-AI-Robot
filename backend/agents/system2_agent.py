from backend.core.agent import BaseAgent


class System2Agent(BaseAgent):
    name = "system2"

    def __init__(self, bus, provider, memory, board):
        super().__init__(bus)
        self.provider, self.memory, self.board = provider, memory, board

    async def plan(self, text, language, image=None):
        self.status("running")
        try:
            return await self.provider.plan(
                text,
                language,
                {
                    "world": self.board.snapshot(),
                    "current_task": self.memory.current,
                    "history": list(self.memory.turns),
                },
                image,
            )
        finally:
            self.status("idle")

    async def observe_proactive(self, language, image):
        self.status("running")
        try:
            return await self.provider.plan_proactive(
                language,
                {
                    "world": self.board.snapshot(),
                    "current_task": self.memory.current,
                    "history": list(self.memory.turns)[-2:],
                },
                image,
            )
        finally:
            self.status("idle")
