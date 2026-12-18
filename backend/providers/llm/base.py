from abc import ABC, abstractmethod

from backend.core.schemas import ActionPlan


class LLMProvider(ABC):
    @abstractmethod
    async def plan(self, text, language, context, image=None) -> ActionPlan: ...

    @abstractmethod
    async def close(self):
        pass
