from abc import ABC, abstractmethod

from .schemas import resources


class BaseAgent(ABC):
    def __init__(self, bus):
        self.bus = bus
        self.state = "idle"

    @property
    @abstractmethod
    def name(self): ...

    def status(self, state):
        if state != self.state:
            self.state = state
            self.bus.emit(self.name, "agent.status", {"status": state})


class ExecutionAgent(BaseAgent):
    def __init__(self, bus, capabilities):
        super().__init__(bus)
        self.capabilities = capabilities
        self.active = set()

    def validate(self, action):
        return (
            action.type in self.types
            and action.type in self.capabilities["actions"]
            and resources(action).issubset(self.capabilities["resources"])
        )

    def track(self, action_id, running):
        if running:
            self.active.add(action_id)
        else:
            self.active.discard(action_id)
        self.status("running" if self.active else "idle")
