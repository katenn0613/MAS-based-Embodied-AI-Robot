from abc import ABC, abstractmethod


class BodyAdapter(ABC):
    @abstractmethod
    def get_capabilities(self): ...

    @abstractmethod
    def dispatch(self, task_id, action_id, action, on_timeout): ...

    @abstractmethod
    def finish(self, action_id): ...

    @abstractmethod
    def stop(self, reason, resources): ...
